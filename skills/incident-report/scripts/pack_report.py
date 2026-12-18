#!/usr/bin/env python3
"""pack_report.py - wrap an HTML report in a password-protected, watermarked,
self-contained HTML file (one file per recipient).

USAGE
  python3 pack_report.py INPUT.html --recipient "Name <email or team>"
                         [-o OUTPUT.html] [--title "..."] [--iterations N]
                         [--lang en|zh] [--no-strip-pdfs] [--no-gzip] [--force]

  The password is asked twice at a hidden prompt. It is never taken from the
  command line. For automation set the environment variable REPORT_PASSWORD
  (note: other processes of the same user can read a process environment).
  Any non-empty password is accepted; its strength is your responsibility.
  Send the password to the recipient over a different channel than the file.

  Default output: <input stem>.locked.<recipient-slug>.html next to the input.
  The input is never modified; an existing output is only replaced with --force.

WHAT THE OUTPUT IS
  One HTML file that makes no network request (a Content-Security-Policy in the
  file forbids all of them). It opens from disk (file://) and is written for
  current Chrome, Edge, Firefox and Safari; it was machine-tested in Chrome
  only, so open one copy in Safari or Firefox before relying on them. It shows
  an unlock screen (English / Chinese); the right password decrypts the report
  in the browser and shows it inside a sandboxed frame under a tiled watermark.
  If a browser cannot decrypt or display it, the page says so.

  Encryption: AES-256-GCM. Key: PBKDF2-HMAC-SHA256, random 16-byte salt,
  600,000 iterations by default (stored in the file). Random 12-byte nonce.
  The payload is the gzip of the input. The recipient string, creation time,
  iteration count and title are authenticated (GCM additional data): editing
  any of them in the file makes decryption fail.

  Visible WITHOUT the password: the recipient string, the creation time, the
  --title text if you give one, and the approximate size of the report.
  Nothing from the report itself (title, text, names, images) is readable.

WHAT THE OPENED REPORT DOES
  * Watermark: "<recipient> . Confidential . <time opened>" tiled over the
    whole view, in present (full-screen) mode and on paper. It is re-created
    if it is removed or hidden.
  * Restrictions: no text selection, context menu, copy/cut, image drag or
    printing (a print shows only a "printing is disabled" notice); the
    report's "Download as PDF" and figure "Copy / Download PNG" buttons are
    hidden. Deck navigation by keyboard keeps working.
  * The decrypted report is kept in memory only. Reloading asks for the
    password again; "Lock" discards it. The report's own saved preferences
    (theme, language, last slide) do not persist between openings.

WHAT THIS DOES NOT DO (read this)
  The encryption protects the file from people who do not have the password.
  It does NOT protect the report from a recipient who has the password: that
  person can decrypt the payload with a short script or the browser developer
  tools and get a clean copy with no watermark and no restrictions, and can
  always photograph the screen. The watermark and the restrictions deter
  casual copying and make a leaked screenshot traceable to one copy; they do
  not prevent copying. Binding the recipient into the encryption stops the
  label being edited in place; it does not stop someone who has the password
  from re-packing the content. A weak password can be guessed offline: use a
  long random one.

OPTIONS
  --recipient TEXT   Required. Baked into this copy; shown on the unlock
                     screen and in the watermark.
  -o, --output PATH  Output file.
  --title TEXT       Browser-tab and heading text of the unlock screen.
                     Default is the generic "Protected document". It is
                     readable without the password: do not put secrets in it.
  --iterations N     PBKDF2 iterations (default 600000, minimum 100000).
  --lang en|zh       Default language of the unlock screen. Without it the
                     browser language decides. The reader can switch.
  --strip-pdfs / --no-strip-pdfs
                     Default: strip. Empties the embedded
                     <script type="application/pdf;base64"> blocks before
                     encryption. They are unreachable anyway because the
                     download button is hidden; stripping cuts the size.
  --no-gzip          Store the payload uncompressed (only for a browser
                     without DecompressionStream; all current ones have it).
  --force            Replace an existing output file.

Needs Python 3.8+ and nothing else. If the "cryptography" package is
installed it is used for AES-GCM; otherwise a built-in implementation is
used, which checks itself against published AES-GCM test vectors on every
run and aborts on any mismatch (it is slow: about 20 s for a 10 MB payload
with --no-strip-pdfs, 1-2 s otherwise). Every output is decrypted again and
compared with the input before it is written.
"""

import argparse
import base64
import datetime
import getpass
import gzip
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import sys
import unicodedata

FORMAT_VERSION = "1"
DEFAULT_ITERATIONS = 600_000
MIN_ITERATIONS = 100_000
B64_LINE = 128  # characters per base64 line; must be a multiple of 4

# Controls of the report that the shell hides. (selector, regex that must match
# the input, description). A missing hook produces a loud warning at pack time.
HIDE_HOOKS = [
    ("#dk-pr", r'id=["\']dk-pr["\']', 'the "Download as PDF" button (#dk-pr)'),
    (".fcp", r'class=["\'][^"\']*\bfcp\b', 'the figure "Copy as image" buttons (.fcp)'),
    (".fdl", r'class=["\'][^"\']*\bfdl\b', 'the figure "Download PNG" buttons (.fdl)'),
]
EXTRA_HIDE = [".cpy"]  # copy-to-clipboard buttons, when the report has them
PDF_BLOCK = re.compile(
    r'(<script\b[^>]*\btype=["\']application/pdf;base64["\'][^>]*>)(.*?)(</script>)',
    re.S | re.I,
)


# --------------------------------------------------------------------------
# AES-256-GCM, standard library only (used when "cryptography" is absent).
# Table-based AES encryption in CTR mode + GHASH, per NIST SP 800-38D.
# --------------------------------------------------------------------------
def _build_aes_tables():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ (p << 1) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    te0 = []
    for s in sbox:
        s2 = ((s << 1) ^ (0x1B if s & 0x80 else 0)) & 0xFF
        te0.append((s2 << 24) | (s << 16) | (s << 8) | (s2 ^ s))
    te1 = [((w >> 8) | (w << 24)) & 0xFFFFFFFF for w in te0]
    te2 = [((w >> 16) | (w << 16)) & 0xFFFFFFFF for w in te0]
    te3 = [((w >> 24) | (w << 8)) & 0xFFFFFFFF for w in te0]
    return sbox, te0, te1, te2, te3


_SBOX, _TE0, _TE1, _TE2, _TE3 = _build_aes_tables()


def _expand_key(key):
    if len(key) != 32:
        raise ValueError("AES-256 key must be 32 bytes")
    w = list(struct.unpack(">8I", key))
    rcon = 1
    S = _SBOX
    for i in range(8, 60):
        t = w[i - 1]
        if i % 8 == 0:
            t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
            t = (S[t >> 24] << 24) | (S[(t >> 16) & 255] << 16) | (S[(t >> 8) & 255] << 8) | S[t & 255]
            t ^= rcon << 24
            rcon = ((rcon << 1) ^ (0x11B if rcon & 0x80 else 0)) & 0xFF
        elif i % 8 == 4:
            t = (S[t >> 24] << 24) | (S[(t >> 16) & 255] << 16) | (S[(t >> 8) & 255] << 8) | S[t & 255]
        w.append(w[i - 8] ^ t)
    return w


def _encrypt_blocks(rk, n0, n1, n2, counter, nblocks):
    """AES-encrypt nblocks blocks (n0,n1,n2,counter+i); return the bytes."""
    T0, T1, T2, T3, S = _TE0, _TE1, _TE2, _TE3, _SBOX
    a0, a1, a2 = n0 ^ rk[0], n1 ^ rk[1], n2 ^ rk[2]
    k3 = rk[3]
    out = []
    add = out.append
    for c in range(counter, counter + nblocks):
        s0, s1, s2, s3 = a0, a1, a2, (c & 0xFFFFFFFF) ^ k3
        i = 4
        for _ in range(13):
            t0 = T0[s0 >> 24] ^ T1[(s1 >> 16) & 255] ^ T2[(s2 >> 8) & 255] ^ T3[s3 & 255] ^ rk[i]
            t1 = T0[s1 >> 24] ^ T1[(s2 >> 16) & 255] ^ T2[(s3 >> 8) & 255] ^ T3[s0 & 255] ^ rk[i + 1]
            t2 = T0[s2 >> 24] ^ T1[(s3 >> 16) & 255] ^ T2[(s0 >> 8) & 255] ^ T3[s1 & 255] ^ rk[i + 2]
            t3 = T0[s3 >> 24] ^ T1[(s0 >> 16) & 255] ^ T2[(s1 >> 8) & 255] ^ T3[s2 & 255] ^ rk[i + 3]
            s0, s1, s2, s3 = t0, t1, t2, t3
            i += 4
        add(((S[s0 >> 24] << 24) | (S[(s1 >> 16) & 255] << 16) | (S[(s2 >> 8) & 255] << 8) | S[s3 & 255]) ^ rk[56])
        add(((S[s1 >> 24] << 24) | (S[(s2 >> 16) & 255] << 16) | (S[(s3 >> 8) & 255] << 8) | S[s0 & 255]) ^ rk[57])
        add(((S[s2 >> 24] << 24) | (S[(s3 >> 16) & 255] << 16) | (S[(s0 >> 8) & 255] << 8) | S[s1 & 255]) ^ rk[58])
        add(((S[s3 >> 24] << 24) | (S[(s0 >> 16) & 255] << 16) | (S[(s1 >> 8) & 255] << 8) | S[s2 & 255]) ^ rk[59])
    return struct.pack(">%dI" % len(out), *out)


def _ghash_tables(h):
    """16 tables of 256 entries: tables[p][b] = (b at byte p) * H in GF(2^128)."""
    R = 0xE1 << 120
    v = [0] * 128
    x = h
    for i in range(128):
        v[i] = x
        x = (x >> 1) ^ (R if x & 1 else 0)
    tables = []
    for p in range(16):
        t = [0] * 256
        for b in range(1, 256):
            low = b & -b
            j = 7 - (low.bit_length() - 1)  # bit 0x80 is index 8p, 0x01 is 8p+7
            t[b] = t[b ^ low] ^ v[8 * p + j]
        tables.append(t)
    return tables


def _ghash(tables, y, data):
    (t0, t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, t13, t14, t15) = tables
    frm = int.from_bytes
    for off in range(0, len(data), 16):
        blk = data[off:off + 16]
        if len(blk) < 16:
            blk = blk + b"\0" * (16 - len(blk))
        b = (y ^ frm(blk, "big")).to_bytes(16, "big")
        y = (t0[b[0]] ^ t1[b[1]] ^ t2[b[2]] ^ t3[b[3]] ^ t4[b[4]] ^ t5[b[5]] ^ t6[b[6]] ^ t7[b[7]]
             ^ t8[b[8]] ^ t9[b[9]] ^ t10[b[10]] ^ t11[b[11]] ^ t12[b[12]] ^ t13[b[13]] ^ t14[b[14]] ^ t15[b[15]])
    return y


def _gcm_crypt(key, nonce, data, aad):
    """CTR-transform data; return (output, function computing the tag for a given ciphertext)."""
    if len(nonce) != 12:
        raise ValueError("nonce must be 12 bytes")
    rk = _expand_key(key)
    n0, n1, n2 = struct.unpack(">3I", nonce)
    nblocks = (len(data) + 15) // 16
    if nblocks > 0xFFFFFFF0:
        raise ValueError("data too long")
    head = _encrypt_blocks(rk, 0, 0, 0, 0, 1)            # H = E(0^128)
    ej0 = _encrypt_blocks(rk, n0, n1, n2, 1, 1)          # E(J0)
    parts = []
    step = 65536
    for b in range(0, nblocks, step):
        parts.append(_encrypt_blocks(rk, n0, n1, n2, 2 + b, min(step, nblocks - b)))
    ks = b"".join(parts)[:len(data)]
    out = (int.from_bytes(data, "big") ^ int.from_bytes(ks, "big")).to_bytes(len(data), "big") if data else b""

    def tag(ciphertext):
        tables = _ghash_tables(int.from_bytes(head, "big"))
        y = _ghash(tables, 0, aad)
        y = _ghash(tables, y, ciphertext)
        y = _ghash(tables, y, struct.pack(">QQ", len(aad) * 8, len(ciphertext) * 8))
        return (y ^ int.from_bytes(ej0, "big")).to_bytes(16, "big")

    return out, tag


def _py_gcm_encrypt(key, nonce, plaintext, aad):
    ct, tag = _gcm_crypt(key, nonce, plaintext, aad)
    return ct + tag(ct)


def _py_gcm_decrypt(key, nonce, blob, aad):
    if len(blob) < 16:
        raise ValueError("authentication failed")
    ct, t = blob[:-16], blob[-16:]
    pt, tag = _gcm_crypt(key, nonce, ct, aad)
    if not hmac.compare_digest(tag(ct), t):
        raise ValueError("authentication failed")
    return pt


def _self_test():
    """Known-answer tests: AES-256 test cases 13, 14 and 16 of the GCM
    specification (McGrew & Viega), plus a tamper check."""
    h = bytes.fromhex
    k0 = bytes(32)
    cases = [
        (k0, bytes(12), b"", b"", "", "530f8afbc74536b9a963b4f1c4cb738b"),
        (k0, bytes(12), bytes(16), b"", "cea7403d4d606b6e074ec5d3baf39d18", "d0d1c8a799996bf0265b98b5d48ab919"),
        (h("feffe9928665731c6d6a8f9467308308feffe9928665731c6d6a8f9467308308"),
         h("cafebabefacedbaddecaf888"),
         h("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72"
           "1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39"),
         h("feedfacedeadbeeffeedfacedeadbeefabaddad2"),
         "522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa"
         "8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662",
         "76fc6ece0f4e1768cddf8853bb2d551b"),
    ]
    for key, nonce, pt, aad, ct_hex, tag_hex in cases:
        out = _py_gcm_encrypt(key, nonce, pt, aad)
        if out != h(ct_hex) + h(tag_hex):
            raise RuntimeError("AES-GCM self-test failed (encrypt)")
        if _py_gcm_decrypt(key, nonce, out, aad) != pt:
            raise RuntimeError("AES-GCM self-test failed (decrypt)")
    bad = bytearray(out)
    bad[0] ^= 1
    try:
        _py_gcm_decrypt(key, nonce, bytes(bad), aad)
    except ValueError:
        pass
    else:
        raise RuntimeError("AES-GCM self-test failed (tamper not detected)")
    try:
        _py_gcm_decrypt(key, nonce, out, aad + b"x")
    except ValueError:
        pass
    else:
        raise RuntimeError("AES-GCM self-test failed (AAD not bound)")


def _backend():
    """Return (name, encrypt, decrypt). Prefer the 'cryptography' package."""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore

        def enc(key, nonce, pt, aad):
            return AESGCM(key).encrypt(nonce, pt, aad)

        def dec(key, nonce, blob, aad):
            return AESGCM(key).decrypt(nonce, blob, aad)

        return "cryptography", enc, dec
    except Exception:
        _self_test()
        return "built-in (self-test passed)", _py_gcm_encrypt, _py_gcm_decrypt


# --------------------------------------------------------------------------
# The HTML shell. Tokens of the form @@NAME@@ are replaced at pack time.
# --------------------------------------------------------------------------
SHELL = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; frame-src blob:; child-src blob:; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex, nofollow, noarchive">
<title>@@TITLE_HTML@@</title>
<style>
:root{color-scheme:light dark;--bg:#f4f5f7;--card:#fff;--fg:#16181d;--mut:#5c6370;--line:#d9dce3;--acc:#1f5fd0;--accfg:#fff;--err:#b3261e;--bar:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#101216;--card:#1a1d23;--fg:#eceef2;--mut:#9aa1ad;--line:#333842;--acc:#7aa7ff;--accfg:#0b1220;--err:#ff8a80;--bar:#1a1d23}}
*{box-sizing:border-box}
html,body{height:100%;margin:0}
body{background:var(--bg);color:var(--fg);font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;-webkit-text-size-adjust:100%}
button{font:inherit;color:inherit}
[hidden]{display:none!important}
#gate{min-height:100%;display:flex;align-items:center;justify-content:center;padding:56px 16px 24px}
.card{width:100%;max-width:420px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:28px 24px 22px}
.lock{width:40px;height:40px;border-radius:10px;border:1px solid var(--line);display:flex;align-items:center;justify-content:center;margin-bottom:14px;color:var(--mut)}
h1{font-size:1.25rem;line-height:1.3;margin:0 0 6px;font-weight:650;overflow-wrap:anywhere}
.lead{margin:0 0 18px;color:var(--mut);font-size:.94rem}
dl{margin:0 0 18px;padding:12px 14px;border:1px solid var(--line);border-radius:10px;font-size:.9rem}
dl div{display:flex;gap:12px;justify-content:space-between;align-items:baseline}
dl div+div{margin-top:6px}
dt{color:var(--mut);flex:none}
dd{margin:0;text-align:right;font-weight:600;overflow-wrap:anywhere;min-width:0}
label{display:block;font-size:.9rem;font-weight:600;margin-bottom:6px}
.pw{display:flex;border:1px solid var(--line);border-radius:10px;background:var(--bg);overflow:hidden}
.pw:focus-within{border-color:var(--acc);box-shadow:0 0 0 3px color-mix(in srgb,var(--acc) 25%,transparent)}
.pw input{flex:1;min-width:0;border:0;background:transparent;color:var(--fg);font:inherit;padding:11px 12px;outline:0}
.pw button{flex:none;border:0;border-left:1px solid var(--line);background:transparent;padding:0 14px;cursor:pointer;font-size:.86rem;color:var(--mut)}
.pw button:focus-visible,.go:focus-visible,.lang:focus-visible,#bar button:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
.go{margin-top:14px;width:100%;border:0;border-radius:10px;background:var(--acc);color:var(--accfg);padding:12px 16px;font-weight:650;cursor:pointer}
.go[disabled]{opacity:.6;cursor:default}
.msg{min-height:1.5em;margin:12px 0 0;font-size:.9rem;color:var(--mut)}
.msg.err{color:var(--err);font-weight:600}
.prog{height:3px;border-radius:2px;background:var(--line);margin-top:8px;overflow:hidden;visibility:hidden}
.prog.on{visibility:visible}
.prog i{display:block;height:100%;width:0;background:var(--acc);transition:width .12s linear}
.note{margin:16px 0 0;padding-top:14px;border-top:1px solid var(--line);font-size:.82rem;color:var(--mut)}
.lang{position:fixed;top:12px;right:14px;border:1px solid var(--line);background:var(--card);border-radius:8px;padding:5px 12px;font-size:.86rem;cursor:pointer;z-index:5}
#bar{position:fixed;top:0;left:0;right:0;height:36px;display:flex;align-items:center;gap:10px;padding:0 10px 0 14px;background:var(--bar);border-bottom:1px solid var(--line);font-size:.82rem;color:var(--mut)}
#bar span{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#bar button{flex:none;border:1px solid var(--line);background:transparent;border-radius:7px;padding:2px 12px;font-size:.82rem;cursor:pointer;color:var(--fg)}
#view{position:fixed;top:36px;left:0;right:0;bottom:0;background:var(--bg)}
#view iframe{display:block;width:100%;height:100%;border:0;background:var(--bg)}
body.open{overflow:hidden}
#pnote{display:none}
@media print{
  body>*{display:none!important}
  body{background:#fff!important}
  #pnote{display:block!important;color:#000;font-size:14pt;text-align:center;padding:4cm 2cm;white-space:pre-line}
}
</style>
</head>
<body>
<button type="button" class="lang" id="lang" lang="zh-CN">中文</button>
<main id="gate">
  <form class="card" id="form" autocomplete="off" novalidate>
    <div class="lock" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></div>
    <h1 id="h1"></h1>
    <p class="lead" data-t="lead"></p>
    <dl>
      <div><dt data-t="forLabel"></dt><dd id="rcp"></dd></div>
      <div><dt data-t="createdLabel"></dt><dd id="created"></dd></div>
    </dl>
    <label for="pw" data-t="pwLabel"></label>
    <div class="pw">
      <input id="pw" type="password" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" aria-describedby="msg">
      <button type="button" id="eye" aria-pressed="false"></button>
    </div>
    <button type="submit" class="go" id="go" data-t="open"></button>
    <p class="msg" id="msg" role="status" aria-live="polite"></p>
    <div class="prog" id="prog" aria-hidden="true"><i></i></div>
  </form>
</main>
<div id="stage" hidden>
  <div id="bar"><span id="barText"></span><button type="button" id="lockBtn" data-t="lock"></button></div>
  <div id="view"></div>
</div>
<div id="pnote"></div>
<noscript><p style="text-align:center;padding:24px">JavaScript is required to open this document.<br>需要启用 JavaScript 才能打开此文档。</p></noscript>
<script type="application/json" id="pr-meta">@@META_JSON@@</script>
<script type="application/octet-stream" id="pr-data">@@DATA@@</script>
<script>
/* Tiled watermark that re-creates itself. Runs in the shell and, as source
   text, inside the framed report. Must be self-contained. */
function prWatermark(text,fx,fy,py){
  var D=document,node=null,mo=null,sig='',stopped=false,timer=0;
  function measure(s){var n=0;for(var i=0;i<s.length;i++)n+=s.charCodeAt(i)>0x2e7f?14:7.7;return n}
  /* One tile holds the rotated line plus its wrapped-around copies, so the
     tile can be shorter than the line is tall and nothing is clipped. */
  var L=measure(text),w=Math.round(Math.max(480,L*0.92+90)),h=Math.round(Math.max(190,L*0.2+40));
  var esc=text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'),rows='';
  for(var ix=-1;ix<=1;ix++)for(var iy=-1;iy<=1;iy++){
    var cx=w/2+ix*w,cy=h/2+iy*h;
    rows+='<text x="'+cx+'" y="'+cy+'" transform="rotate(-23 '+cx+' '+cy+')">'+esc+'</text>';
  }
  var svg='<svg xmlns="'+['http:','','www.w3'+'.org','2000','svg'].join('/')+'" width="'+w+'" height="'+h+'">'+
    '<g text-anchor="middle" dominant-baseline="middle" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,PingFang SC,Microsoft YaHei,sans-serif" '+
    'font-size="14" font-weight="600" fill="#7d7d7d" fill-opacity="@@WM_OPACITY@@">'+rows+'</g></svg>';
  var bg='url("data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg)+'")';
  var pos=Math.round((fx||0)*w)+'px '+Math.round((fy||0)*h+(py||0))+'px';
  var css='position:fixed!important;top:0!important;left:0!important;right:0!important;bottom:0!important;width:auto!important;height:auto!important;'+
    'min-width:100vw!important;min-height:100vh!important;margin:0!important;padding:0!important;border:0!important;z-index:2147483647!important;'+
    'pointer-events:none!important;display:block!important;visibility:visible!important;opacity:1!important;transform:none!important;'+
    'filter:none!important;clip:auto!important;clip-path:none!important;-webkit-mask:none!important;mask:none!important;content-visibility:visible!important;'+
    'background-color:transparent!important;background-repeat:repeat!important;background-position:'+pos+'!important;background-size:auto!important;'+
    'background-image:'+bg+'!important;-webkit-print-color-adjust:exact!important;print-color-adjust:exact!important;';
  function want(){
    var f=D.fullscreenElement||D.webkitFullscreenElement;
    if(f&&f!==D.documentElement&&f!==D.body&&!/^(IFRAME|IMG|VIDEO|CANVAS|OBJECT|EMBED)$/.test(f.tagName))return f;
    return D.documentElement;
  }
  function ok(){
    if(!node||!node.isConnected||node.parentNode!==want())return false;
    if(node.getAttribute('style')!==sig||node.hasAttribute('hidden')||node.childNodes.length)return false;
    var cs=getComputedStyle(node);
    return cs.display==='block'&&cs.visibility==='visible'&&cs.opacity==='1'&&cs.backgroundImage!=='none'&&cs.position==='fixed';
  }
  function ensure(){
    if(stopped||ok())return;
    if(mo)mo.disconnect();
    if(node&&node.parentNode)node.parentNode.removeChild(node);
    node=D.createElement('div');
    node.setAttribute('aria-hidden','true');
    node.style.cssText=css;
    var host=want();
    host.appendChild(node);
    sig=node.getAttribute('style');
    mo=new MutationObserver(function(){ensure()});
    mo.observe(host,{childList:true});
    mo.observe(node,{attributes:true,childList:true});
  }
  D.addEventListener('fullscreenchange',ensure,true);
  D.addEventListener('webkitfullscreenchange',ensure,true);
  timer=setInterval(ensure,1000);
  ensure();
  return {stop:function(){stopped=true;clearInterval(timer);if(mo)mo.disconnect();if(node&&node.parentNode)node.parentNode.removeChild(node);node=null}};
}

/* Restrictions inside the framed report. Injected as source text ahead of
   the report's own scripts; must be self-contained. */
function prGuard(cfg,wm){
  var D=document,W=window,R=D.documentElement;
  function note(){if(R.getAttribute('data-pr-note')!==cfg.note)R.setAttribute('data-pr-note',cfg.note)}
  note();
  function stop(e){e.preventDefault();e.stopPropagation()}
  ['contextmenu','copy','cut','dragstart','selectstart'].forEach(function(t){W.addEventListener(t,stop,true)});
  W.addEventListener('keydown',function(e){
    if((e.metaKey||e.ctrlKey)&&!e.altKey&&/^[pscxau]$/i.test(e.key))stop(e);
  },true);
  W.addEventListener('click',function(e){
    var a=e.target&&e.target.closest&&e.target.closest('a[download]');
    if(a)stop(e);
  },true);
  /* In a sandboxed frame the browser refuses "#fragment" navigation of a
     blob: document, so in-page links are carried out here: same URL change,
     same scroll, same hashchange event. Other links are not followed. */
  W.addEventListener('click',function(e){
    var a=e.target&&e.target.closest&&e.target.closest('a[href]');
    if(!a||e.defaultPrevented)return;
    var h=a.getAttribute('href')||'';
    e.preventDefault();
    if(h.charAt(0)!=='#'||h.length<2)return;
    var old=location.href;
    try{history.replaceState(history.state,'',h)}
    catch(x){try{location.hash=h}catch(y){}return} /* native route where the browser allows it */
    var el=null;
    try{el=D.getElementById(decodeURIComponent(h.slice(1)))}catch(x){}
    if(el&&el.scrollIntoView)el.scrollIntoView();
    try{W.dispatchEvent(new HashChangeEvent('hashchange',{oldURL:old,newURL:location.href}))}catch(x){}
  },false);
  try{W.print=function(){}}catch(e){}
  try{
    var ac=HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click=function(){if(this.hasAttribute('download')||/^(blob|data):/i.test(this.getAttribute('href')||''))return;return ac.apply(this,arguments)};
  }catch(e){}
  try{
    var no=function(){return Promise.reject(new Error('disabled'))};
    if(W.Clipboard&&Clipboard.prototype){Clipboard.prototype.write=no;Clipboard.prototype.writeText=no}
    var ex=D.execCommand;
    D.execCommand=function(c){if(/^(copy|cut)$/i.test(c))return false;return ex.apply(D,arguments)};
  }catch(e){}
  /* Generic fallback: hide any control whose label says it exports content. */
  var RX=/download|save as|export|print|copy|\bpdf\b|\bpng\b|下载|保存|导出|打印|复制|拷贝/i;
  function scan(){
    note();
    var els=D.querySelectorAll('button,[role="button"],a[download],input[type="button"],input[type="submit"]');
    for(var i=0;i<els.length;i++){
      var el=els[i];
      if(el.hasAttribute('data-pr-hide'))continue;
      var lab=(el.getAttribute('aria-label')||'')+' '+(el.getAttribute('title')||'')+' '+(el.value||'');
      var tx=el.textContent||'';
      if(tx.length<=80)lab+=' '+tx;
      if(el.matches('a[download]')||el.matches(cfg.hide)||RX.test(lab)){el.setAttribute('data-pr-hide','');el.setAttribute('tabindex','-1');el.setAttribute('aria-hidden','true')}
    }
  }
  var pend=0;
  function later(){if(!pend)pend=setTimeout(function(){pend=0;scan()},150)}
  D.addEventListener('DOMContentLoaded',function(){scan();new MutationObserver(later).observe(R,{childList:true,subtree:true})});
  W.addEventListener('load',scan);
  W.addEventListener('message',function(e){
    if(e.source!==W.parent||!e.data||e.data.t!==cfg.tok||typeof e.data.key!=='string')return;
    try{(D.body||D).dispatchEvent(new KeyboardEvent('keydown',{key:e.data.key,bubbles:true,cancelable:true}))}catch(x){}
  });
  wm(cfg.text);
  try{W.parent.postMessage({t:cfg.tok,ready:1},'*')}catch(e){}
}

(function(){
'use strict';
var META=JSON.parse(document.getElementById('pr-meta').textContent);
var T={
 en:{title:'Protected document',lead:'This document is encrypted. Enter the password to open it.',forLabel:'Prepared for',createdLabel:'Created',
     pwLabel:'Password',show:'Show',hide:'Hide',showAria:'Show password',hideAria:'Hide password',open:'Open',
     kdf:'Checking password…',dec:'Decoding… ',opening:'Opening…',wrong:'Wrong password.',empty:'Enter the password.',
     nocrypto:'This browser cannot decrypt the document here (Web Crypto is not available). Open the file in a current version of Chrome, Edge, Firefox or Safari.',
     nogzip:'This browser is too old to open the document. Use a current version of Chrome, Edge, Firefox or Safari.',
     failed:'The document could not be opened. The file may be damaged.',
     noframe:'This browser could not display the document. Open the file in a current version of Chrome, Edge or Firefox.',
     conf:'Confidential',lock:'Lock',note:'This copy is marked with the recipient’s name. Do not forward it.',
     print:'Printing is disabled for this document.',frame:'Document',other:'中文',otherLang:'zh-CN'},
 zh:{title:'受保护的文档',lead:'此文档已加密，请输入密码后打开。',forLabel:'接收人',createdLabel:'创建时间',
     pwLabel:'密码',show:'显示',hide:'隐藏',showAria:'显示密码',hideAria:'隐藏密码',open:'打开',
     kdf:'正在验证密码…',dec:'正在解码… ',opening:'正在打开…',wrong:'密码错误。',empty:'请输入密码。',
     nocrypto:'当前浏览器环境不支持 Web Crypto，无法解密此文档。请使用最新版 Chrome、Edge、Firefox 或 Safari 打开。',
     nogzip:'浏览器版本过旧，无法打开此文档。请使用最新版 Chrome、Edge、Firefox 或 Safari。',
     failed:'无法打开文档，文件可能已损坏。',
     noframe:'当前浏览器无法显示此文档，请改用最新版 Chrome、Edge 或 Firefox 打开。',
     conf:'机密',lock:'锁定',note:'本副本带有接收人水印，请勿转发。',
     print:'此文档已禁用打印。',frame:'文档',other:'English',otherLang:'en'}
};
function $(id){return document.getElementById(id)}
var lang=META.lang==='en'||META.lang==='zh'?META.lang:(/^zh\b/i.test(navigator.language||'')?'zh':'en');
var gate=$('gate'),stage=$('stage'),form=$('form'),pw=$('pw'),eye=$('eye'),go=$('go'),msg=$('msg'),prog=$('prog'),view=$('view');
var busy=false,fails=0,cipher=null,frame=null,url=null,wm=null,tok='',opened='',msgKey='',msgErr=false,ready=false,watch=0;

function stamp(d){
  function p(n){return (n<10?'0':'')+n}
  var o=-d.getTimezoneOffset(),a=Math.abs(o);
  return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+' '+p(d.getHours())+':'+p(d.getMinutes())+' UTC'+(o<0?'-':'+')+Math.floor(a/60)+(a%60?':'+p(a%60):'');
}
function wmText(){return META.recipient+' · '+T[lang].conf+' · '+opened}
function setMsg(key,err,extra){msgKey=key;msgErr=!!err;msg.textContent=key?T[lang][key]+(extra||''):'';msg.className='msg'+(err?' err':'')}
function apply(){
  var t=T[lang];
  document.documentElement.lang=lang==='zh'?'zh-CN':'en';
  document.title=META.title||t.title;
  $('h1').textContent=META.title||t.title;
  [].forEach.call(document.querySelectorAll('[data-t]'),function(el){el.textContent=t[el.getAttribute('data-t')]});
  $('rcp').textContent=META.recipient;
  var d=new Date(META.created);
  $('created').textContent=isNaN(d)?META.created:stamp(d);
  var shown=pw.type==='text';
  eye.textContent=shown?t.hide:t.show;eye.setAttribute('aria-label',shown?t.hideAria:t.showAria);eye.setAttribute('aria-pressed',shown?'true':'false');
  $('lang').textContent=t.other;$('lang').lang=t.otherLang;
  if(msgKey&&msgKey!=='dec')msg.textContent=t[msgKey];
  $('barText').textContent=t.forLabel+(lang==='zh'?'：':' ')+META.recipient+' · '+t.conf;
  $('pnote').textContent=t.print+(opened?'\n'+wmText():'');
  if(frame)frame.title=t.frame;
}
$('lang').addEventListener('click',function(){lang=lang==='zh'?'en':'zh';apply()});
eye.addEventListener('click',function(){pw.type=pw.type==='password'?'text':'password';apply();pw.focus()});

function b64(s){var b=atob(s),u=new Uint8Array(b.length);for(var i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u}
function tick(){return new Promise(function(r){setTimeout(r,0)})}
function sleep(ms){return new Promise(function(r){setTimeout(r,ms)})}
function bar(f){prog.className=f==null?'prog':'prog on';prog.firstChild.style.width=Math.round((f||0)*100)+'%'}

async function decode(){
  if(cipher)return cipher;
  var s=$('pr-data').textContent,n=s.length,step=(META.line+1)*4096,out=new Uint8Array(META.size),o=0;
  for(var i=0;i<n;i+=step){
    var bin=atob(s.substr(i,step)),m=bin.length;
    if(o+m>out.length)throw new Error('size');
    for(var j=0;j<m;j++)out[o+j]=bin.charCodeAt(j);
    o+=m;
    var f=Math.min(1,(i+step)/n);
    setMsg('dec',false,Math.round(f*100)+'%');bar(f);
    await tick();
  }
  if(o!==out.length)throw new Error('size');
  cipher=out;return out;
}
function aad(){
  return new TextEncoder().encode(['pack_report',String(META.v),META.recipient,META.created,String(META.iter),META.comp,META.title].join('\n'));
}
var WRONG={};
async function decrypt(pass){
  var km=await crypto.subtle.importKey('raw',new TextEncoder().encode(pass.normalize('NFC')),'PBKDF2',false,['deriveKey']);
  var key=await crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt:b64(META.salt),iterations:META.iter},km,{name:'AES-GCM',length:256},false,['decrypt']);
  var data=await decode();
  setMsg('opening');bar(1);
  var plain;
  try{plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:b64(META.nonce),additionalData:aad(),tagLength:128},key,data)}
  catch(e){throw WRONG}
  if(META.comp==='gzip')plain=await new Response(new Blob([plain]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  return new TextDecoder('utf-8').decode(plain);
}
function safeJSON(o){return JSON.stringify(o).replace(/</g,'\\u003c').split(String.fromCharCode(0x2028)).join('\\u2028').split(String.fromCharCode(0x2029)).join('\\u2029')}
function show(html){
  opened=stamp(new Date());
  var r=new Uint8Array(16);crypto.getRandomValues(r);
  tok=[].map.call(r,function(x){return (x<16?'0':'')+x.toString(16)}).join('');
  var cfg={text:wmText(),note:T[lang].print+'\n'+wmText(),tok:tok,hide:@@HIDE_JSON@@};
  var S='scr'+'ipt';
  var inj='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; font-src data:; media-src data: blob:; base-uri \'none\'; form-action \'none\'">'+
    '<style>*{-webkit-user-select:none!important;user-select:none!important;-webkit-touch-callout:none!important}'+
    'img,svg,a{-webkit-user-drag:none!important}'+
    cfg.hide+',[data-pr-hide]{display:none!important}'+
    '@media print{body{display:none!important}html{background:#fff!important}'+
    'html::before{content:attr(data-pr-note)!important;display:block!important;color:#000!important;font:14pt/1.5 sans-serif!important;text-align:center!important;padding:4cm 2cm!important;white-space:pre-line!important}}'+
    '</style><'+S+'>('+prGuard.toString()+')('+safeJSON(cfg)+','+prWatermark.toString()+')</'+S+'>';
  var m=/<head\b[^>]*>/i.exec(html)||/<html\b[^>]*>/i.exec(html)||/<!doctype[^>]*>/i.exec(html);
  var at=m?m.index+m[0].length:0;
  var blob=new Blob([html.slice(0,at),inj,html.slice(at)],{type:'text/html;charset=utf-8'});
  html=null;
  url=URL.createObjectURL(blob);
  frame=document.createElement('iframe');
  frame.setAttribute('sandbox','allow-scripts');
  frame.setAttribute('allowfullscreen','');
  frame.setAttribute('referrerpolicy','no-referrer');
  frame.title=T[lang].frame;
  frame.addEventListener('load',function(){try{this.focus()}catch(e){}});
  frame.src=url;
  view.appendChild(frame);
  ready=false;clearTimeout(watch);
  watch=setTimeout(function(){if(frame&&!ready){lock();setMsg('noframe',true)}},5000);
  gate.hidden=true;$('lang').hidden=true;stage.hidden=false;document.body.className='open';
  apply();
}
function lock(){
  try{if(document.fullscreenElement&&document.exitFullscreen)document.exitFullscreen()}catch(e){}
  clearTimeout(watch);
  if(wm){wm.stop();wm=null}
  if(frame){try{frame.src='about:blank'}catch(e){}if(frame.parentNode)frame.parentNode.removeChild(frame);frame=null}
  if(url){URL.revokeObjectURL(url);url=null}
  opened='';tok='';
  stage.hidden=true;gate.hidden=false;$('lang').hidden=false;document.body.className='';
  pw.value='';pw.type='password';setMsg('');bar(null);apply();
  try{pw.focus()}catch(e){}
}
$('lockBtn').addEventListener('click',lock);
window.addEventListener('beforeprint',function(){if(frame&&!wm)wm=prWatermark(wmText())});
window.addEventListener('afterprint',function(){if(wm){wm.stop();wm=null}});
window.addEventListener('message',function(e){
  if(frame&&tok&&e.source===frame.contentWindow&&e.data&&e.data.t===tok&&e.data.ready)ready=true;
});
window.addEventListener('pagehide',function(){if(url){URL.revokeObjectURL(url);url=null}});
/* Keys pressed while the shell (not the report) has focus go to the report. */
document.addEventListener('keydown',function(e){
  if(!frame||e.metaKey||e.ctrlKey||e.altKey)return;
  var k=e.key,onBtn=e.target&&e.target.tagName==='BUTTON';
  if(k==='Tab'||(onBtn&&(k===' '||k==='Enter')))return;
  if(/^(Arrow|Page)/.test(k)||k===' '||k==='Home'||k==='End'||k==='f'||k==='F'){
    e.preventDefault();
    try{frame.focus();frame.contentWindow.postMessage({t:tok,key:k},'*')}catch(x){}
  }
});
form.addEventListener('submit',async function(e){
  e.preventDefault();
  if(busy)return;
  var pass=pw.value;
  if(!pass){setMsg('empty',true);pw.focus();return}
  busy=true;go.disabled=true;pw.readOnly=true;setMsg('kdf');bar(0);
  var t0=Date.now(),html=null,err=null;
  try{html=await decrypt(pass)}catch(x){err=x}
  pass='';
  if(err===WRONG){
    fails++;
    var wait=900+Math.min(fails,8)*250-(Date.now()-t0);
    if(wait>0)await sleep(wait);
    setMsg('wrong',true);bar(null);
  }else if(err){
    setMsg('failed',true);bar(null);
  }else{
    fails=0;pw.value='';pw.type='password';setMsg('');bar(null);
    try{show(html)}catch(x){lock();setMsg('failed',true)}
    html=null;
  }
  busy=false;go.disabled=false;pw.readOnly=false;
  if(!frame){try{pw.focus();pw.select()}catch(x){}}
});
apply();
if(!(window.crypto&&crypto.subtle&&window.TextEncoder&&window.Blob)){setMsg('nocrypto',true);go.disabled=true;pw.disabled=true}
else if(META.comp==='gzip'&&typeof DecompressionStream==='undefined'){setMsg('nogzip',true);go.disabled=true;pw.disabled=true}
else{try{pw.focus()}catch(e){}}
})();
</script>
</body>
</html>
"""

WM_OPACITY = "0.22"


def _html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _json_for_script(obj):
    s = json.dumps(obj, ensure_ascii=True, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _slug(text):
    s = unicodedata.normalize("NFKC", text).lower()
    s = re.sub(r"[^\w]+", "-", s, flags=re.UNICODE).strip("-_")
    return s[:48].strip("-_") or "recipient"


def _aad(recipient, created, iterations, comp, title):
    return "\n".join(["pack_report", FORMAT_VERSION, recipient, created, str(iterations), comp, title]).encode("utf-8")


def _die(msg, code=2):
    sys.stderr.write("pack_report: error: %s\n" % msg)
    sys.exit(code)


def _warn(msg):
    line = "!" * 72
    sys.stderr.write("\n%s\nWARNING: %s\n%s\n\n" % (line, msg, line))


def _read_password():
    env = os.environ.get("REPORT_PASSWORD")
    if env is not None:
        pw = env
        source = "environment variable REPORT_PASSWORD"
    else:
        if not sys.stdin.isatty():
            _die("no terminal for the password prompt; run interactively or set REPORT_PASSWORD")
        pw = getpass.getpass("Password for this copy (not shown): ")
        if getpass.getpass("Repeat password: ") != pw:
            _die("the two passwords do not match")
        source = "prompt"
    if not pw:
        _die("the password is empty")
    return unicodedata.normalize("NFC", pw), source


def build(html_text, password, recipient, title, iterations, lang, strip_pdfs, use_gzip, created=None):
    """Return (output_html, info dict). Does not touch the file system."""
    warnings = []
    info = {"stripped_blocks": 0, "stripped_bytes": 0}
    payload_text = html_text
    blocks = PDF_BLOCK.findall(html_text)
    if strip_pdfs:
        def _empty(m):
            info["stripped_blocks"] += 1
            info["stripped_bytes"] += len(m.group(2))
            return m.group(1) + m.group(3)
        payload_text = PDF_BLOCK.sub(_empty, html_text)
        if info["stripped_blocks"] not in (0, 2):
            warnings.append("--strip-pdfs expected 2 embedded PDF blocks "
                            '(<script type="application/pdf;base64">) and found %d' % info["stripped_blocks"])
    info["pdf_blocks_kept"] = 0 if strip_pdfs else len(blocks)
    for sel, rx, what in HIDE_HOOKS:
        if sel == "#dk-pr" and not blocks:
            continue  # a report built without embedded PDFs has no PDF button
        if not re.search(rx, payload_text):
            warnings.append("expected hook not found in the input: %s. The report layout may have changed. The generic "
                            "label-based fallback still runs in the browser: open the output and "
                            "check that no download/copy button is visible" % what)
    if not re.search(r"<head\b[^>]*>", payload_text, re.I):
        warnings.append("the input has no <head> tag; the restrictions are injected at the start instead")

    plain = payload_text.encode("utf-8")
    comp = "gzip" if use_gzip else "none"
    body = gzip.compress(plain, compresslevel=9, mtime=0) if use_gzip else plain

    if created is None:
        created = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    aad = _aad(recipient, created, iterations, comp, title)
    backend, enc, dec = _backend()
    blob = enc(key, nonce, body, aad)
    # Decrypt again before anything is written.
    back = dec(key, nonce, blob, aad)
    if use_gzip:
        back = gzip.decompress(back)
    if back != plain:
        raise RuntimeError("round-trip check failed; nothing was written")
    del key

    b64 = base64.b64encode(blob).decode("ascii")
    data = "\n".join(b64[i:i + B64_LINE] for i in range(0, len(b64), B64_LINE))
    meta = {
        "v": int(FORMAT_VERSION), "kdf": "PBKDF2-HMAC-SHA256", "iter": iterations,
        "cipher": "AES-256-GCM", "salt": base64.b64encode(salt).decode(), "nonce": base64.b64encode(nonce).decode(),
        "comp": comp, "size": len(blob), "line": B64_LINE,
        "recipient": recipient, "created": created, "title": title, "lang": lang,
    }
    hide = ",".join([h[0] for h in HIDE_HOOKS] + EXTRA_HIDE)
    out = SHELL
    for token, value in (
        ("@@TITLE_HTML@@", _html_escape(title or "Protected document")),
        ("@@WM_OPACITY@@", WM_OPACITY),
        ("@@HIDE_JSON@@", _json_for_script(hide)),
        ("@@META_JSON@@", _json_for_script(meta)),
        ("@@DATA@@", data),
    ):
        if out.count(token) != 1:
            raise RuntimeError("template token %s" % token)
        out = out.replace(token, value)
    info.update(backend=backend, plain_bytes=len(plain), body_bytes=len(body), comp=comp,
                created=created, sha256=hashlib.sha256(plain).hexdigest(), warnings=warnings)
    return out, info


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="pack_report.py", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter, usage=argparse.SUPPRESS)
    ap.add_argument("input", metavar="INPUT.html", help=argparse.SUPPRESS)
    ap.add_argument("--recipient", required=True, help=argparse.SUPPRESS)
    ap.add_argument("-o", "--output", help=argparse.SUPPRESS)
    ap.add_argument("--title", default="", help=argparse.SUPPRESS)
    ap.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS, help=argparse.SUPPRESS)
    ap.add_argument("--lang", choices=["en", "zh"], default=None, help=argparse.SUPPRESS)
    ap.add_argument("--strip-pdfs", dest="strip_pdfs", action="store_true", default=True, help=argparse.SUPPRESS)
    ap.add_argument("--no-strip-pdfs", dest="strip_pdfs", action="store_false", help=argparse.SUPPRESS)
    ap.add_argument("--no-gzip", dest="gzip", action="store_false", default=True, help=argparse.SUPPRESS)
    ap.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    recipient = unicodedata.normalize("NFC", " ".join(args.recipient.split()))
    if not recipient:
        _die("--recipient is empty")
    if len(recipient) > 120:
        _die("--recipient is longer than 120 characters")
    title = unicodedata.normalize("NFC", " ".join(args.title.split()))
    if len(title) > 120:
        _die("--title is longer than 120 characters")
    for name, value in (("--recipient", recipient), ("--title", title)):
        if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp") for c in value):
            _die("%s contains control or invisible characters" % name)
    if args.iterations < MIN_ITERATIONS:
        _die("--iterations must be at least %d" % MIN_ITERATIONS)
    if args.iterations > 50_000_000:
        _die("--iterations is unreasonably high; the browser would take minutes to unlock")

    src = os.path.abspath(args.input)
    if not os.path.isfile(src):
        _die("input file not found: %s" % args.input)
    if args.output:
        dst = os.path.abspath(args.output)
    else:
        stem = os.path.splitext(os.path.basename(src))[0]
        dst = os.path.join(os.path.dirname(src), "%s.locked.%s.html" % (stem, _slug(recipient)))
    if os.path.isdir(dst):
        _die("output path is a directory: %s" % dst)
    if os.path.exists(dst) and os.path.samefile(src, dst) or os.path.realpath(src) == os.path.realpath(dst):
        _die("the output would overwrite the input; choose another -o")
    if os.path.exists(dst) and not args.force:
        _die("output exists: %s (use --force to replace it)" % dst)

    with open(src, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        _die("the input is not UTF-8 text")
    if text.startswith(chr(0xFEFF)):
        text = text[1:]
    if 'id="pr-meta"' in text and 'id="pr-data"' in text:
        _die("the input is already a packed file")

    password, source = _read_password()
    if args.iterations < DEFAULT_ITERATIONS:
        _warn("--iterations %d is below the recommended %d" % (args.iterations, DEFAULT_ITERATIONS))

    out, info = build(text, password, recipient, title, args.iterations, args.lang or "auto",
                      args.strip_pdfs, args.gzip)
    del password
    for w in info["warnings"]:
        _warn(w)

    data = out.encode("utf-8")
    tmp = "%s.tmp-%s" % (dst, secrets.token_hex(4))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

    mb = lambda n: "%.2f MB" % (n / 1e6)
    p = lambda k, v: print("  %-18s %s" % (k, v))
    print("Packed.")
    p("output", dst)
    p("recipient", recipient + "   (readable without the password)")
    p("created", info["created"])
    p("password from", source)
    p("input", "%s  (%s)" % (os.path.basename(src), mb(len(raw))))
    if args.strip_pdfs:
        if info["stripped_blocks"]:
            p("embedded PDFs", "stripped: %d block(s), %s removed (--no-strip-pdfs keeps them)"
              % (info["stripped_blocks"], mb(info["stripped_bytes"])))
        else:
            p("embedded PDFs", "none in the input; nothing to strip")
    else:
        p("embedded PDFs", "kept: %d block(s)" % info["pdf_blocks_kept"])
    p("payload", "%s -> %s (%s)" % (mb(info["plain_bytes"]), mb(info["body_bytes"]), info["comp"]))
    p("payload sha256", info["sha256"])
    p("encryption", "AES-256-GCM, PBKDF2-HMAC-SHA256 x %d, backend: %s" % (args.iterations, info["backend"]))
    p("output size", mb(len(data)))
    p("round trip", "ok (decrypted again and compared before writing)")
    if info["warnings"]:
        p("warnings", "%d (see above)" % len(info["warnings"]))
    print("Send the password over a different channel than the file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
