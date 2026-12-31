"""Thirty generated screens with known boxes, for the model race. Local pages only, never a real desktop.

Every screen has one pointing request (`ask`, `target`) and one question with a checkable answer
(`question`, `accept`: regular expressions, any one is enough; `reject`: none may match).
The accepted answers are part of this file, so they are fixed before a run.
"""

from __future__ import annotations

import asyncio
import base64
import html
import json
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SIZE = (1920, 1080)


@dataclass(frozen=True)
class Page:
    id: str
    kind: str
    title: str
    body: str
    ask: str
    target: str
    question: str
    accept: tuple[str, ...]
    reject: tuple[str, ...] = ()


@dataclass
class Shot:
    page: Page
    png: Path
    elements: list[dict] = field(default_factory=list)      # role, name, box, id
    boxes: dict[str, list[float]] = field(default_factory=dict)


CSS = """
*{box-sizing:border-box;margin:0}body{font:14px 'Segoe UI';width:1920px;height:1080px;overflow:hidden;background:#f3f3f3;color:#1b1b1b}
.bar{height:36px;background:#fff;border-bottom:1px solid #ddd;display:flex;align-items:center;padding:0 14px;gap:18px;font-size:13px}
.dark{background:#1e1e1e;color:#d4d4d4}.dark .bar{background:#323233;border-color:#222;color:#ccc}
.side{position:absolute;top:36px;bottom:0;left:0;width:300px;background:#fafafa;border-right:1px solid #ddd;padding:12px}
.dark .side{background:#252526;border-color:#1b1b1b}.side div{padding:9px 12px;border-radius:5px}.side .on{background:#e5e5e5;font-weight:600}.dark .side .on{background:#37373d}
.main{position:absolute;top:36px;left:300px;right:0;bottom:0;padding:28px 40px}.main h1{font-size:26px;margin-bottom:18px}
.row{display:flex;align-items:center;justify-content:space-between;background:#fff;border:1px solid #e2e2e2;border-radius:6px;padding:14px 20px;margin-bottom:8px;max-width:1100px}
.row small{display:block;color:#666;font-size:12px}button,.btn{font:14px 'Segoe UI';padding:7px 18px;border:1px solid #bbb;border-radius:4px;background:#fdfdfd;display:inline-block}
.go{background:#0067c0;color:#fff;border-color:#0067c0}.sw{width:42px;height:21px;border-radius:11px;background:#0067c0}.sw.off{background:#bbb}
pre{font:15px/24px Consolas;white-space:pre}.code{position:absolute;top:72px;left:300px;right:0;height:640px;padding:14px 20px}.tabs{position:absolute;top:36px;left:300px;right:0;height:36px;background:#2d2d2d;display:flex}
.tabs div{padding:8px 18px;border-right:1px solid #222;font-size:13px}.tabs .on{background:#1e1e1e;color:#fff}.term{position:absolute;left:300px;right:0;top:720px;bottom:24px;border-top:1px solid #444;padding:10px 20px;font:14px/21px Consolas;white-space:pre-wrap}
.status{position:absolute;left:0;right:0;bottom:0;height:24px;background:#007acc;color:#fff;font-size:12px;padding:3px 14px;display:flex;gap:22px}
label{display:block;margin:14px 0 5px;font-weight:600}input{font:14px 'Segoe UI';width:440px;padding:8px 10px;border:1px solid #999;border-radius:4px;background:#fff}.err{color:#c42b1c;font-size:13px;margin-top:4px}
.cards{display:flex;gap:18px;margin-bottom:24px}.card{background:#fff;border:1px solid #e0e0e0;border-radius:8px;padding:18px 24px;width:290px}.card b{display:block;font-size:30px;margin-top:6px}
table{border-collapse:collapse;background:#fff;width:1200px}td,th{border-bottom:1px solid #e6e6e6;padding:10px 16px;text-align:left}[dir=rtl] td,[dir=rtl] th{text-align:right}
[dir=rtl] .side{left:auto;right:0;border-right:0;border-left:1px solid #ddd}[dir=rtl] .main{left:0;right:300px}
"""


def e(text: str) -> str:
    return html.escape(text)


def el(role: str, name: str, *, id: str = "", tag: str = "div", cls: str = "", label: str = "") -> str:
    """One element that a screen reader would see."""
    return (f'<{tag} data-n="{role}"' + (f' id="{id}"' if id else "") + (f' class="{cls}"' if cls else "")
            + (f' aria-label="{e(label)}"' if label else "") + f">{e(name)}</{tag}>")


def bar(items: list[str], title: str = "") -> str:
    return '<div class="bar">' + "".join(el("menu item", i, tag="span") for i in items) + \
           (f'<span style="margin-inline-start:auto">{e(title)}</span>' if title else "") + "</div>"


def side(items: list[str], on: int, ids: dict[int, str] | None = None) -> str:
    ids = ids or {}
    return '<div class="side">' + "".join(
        el("item", name, cls="on" if i == on else "", id=ids.get(i, "")) for i, name in enumerate(items)) + "</div>"


def settings(id, heading, nav, on, rows, ask, target, question, accept, reject=(), rtl=False, nav_ids=None):
    """rows: (id, name, detail, control) where control is 'on', 'off' or a button's text."""
    out = []
    for rid, name, detail, control in rows:
        knob = (f'<div class="sw {"off" if control == "off" else ""}" data-n="switch" id="{rid}" '
                f'aria-label="{e(name)}: {control}"></div>') if control in ("on", "off") else \
            el("button", control, tag="button", id=rid)
        out.append(f'<div class="row" id="row_{rid}"><div>{e(name)}<small>{e(detail)}</small></div>{knob}</div>')
    body = bar([], heading) + side(nav, on, nav_ids) + f'<div class="main"><h1>{e(heading)}</h1>{"".join(out)}</div>'
    return Page(id, "settings", heading, f'<div dir="{"rtl" if rtl else "ltr"}">{body}</div>', ask, target,
                question, accept, reject)


def editor(id, file, files, code, term, ask, target, question, accept, reject=(), ids=None, status="Ln 7, Col 12", start=1):
    """`target` words inside the code are wrapped by `<<id|text>>`. `start` is the number of the first line."""
    lines = []
    for n, line in enumerate(code.strip("\n").split("\n"), start):
        body, rest, first = "", line, ""
        while "<<" in rest:
            before, _, rest = rest.partition("<<")
            tag, _, rest = rest.partition("|")
            word, _, rest = rest.partition(">>")
            body += e(before) + f'<span id="{tag}">{e(word)}</span>'
            first = first or f' id="line_{tag}"'
        lines.append(f'<span style="color:#858585">{n:>3}</span>  <span{first}>{body}{e(rest)}</span>')
    ids = ids or {}
    body = (bar(["File", "Edit", "Selection", "View", "Go", "Run", "Terminal", "Help"], f"{file} - demo")
            + side(files, files.index(file), {files.index(k): v for k, v in ids.items() if k in files})
            + '<div class="tabs">' + el("tab", file, cls="on") + el("tab", "Settings") + "</div>"
            + f'<div class="code"><pre>{chr(10).join(lines)}</pre></div>'
            + '<div class="term" data-n="text">' + e(term) + "</div>"
            + '<div class="status">' + el("button", "main*", tag="span", id="branch") + el("button", status, tag="span", id="lncol")
            + el("button", "Spaces: 4", tag="span", id="spaces") + el("button", "UTF-8", tag="span", id="enc")
            + el("button", "Python 3.12.4", tag="span", id="lang") + "</div>")
    return Page(id, "code", file, f'<div class="dark" style="height:1080px">{body}</div>', ask, target, question,
                accept, reject)


def form(id, heading, fields, buttons, ask, target, question, accept, reject=(), rtl=False):
    """fields: (id, label, value, error); buttons: (id, text, primary)."""
    rows = "".join(
        f'<div id="row_{fid}"><label>{e(label)}</label><input data-n="field" id="{fid}" aria-label="{e(label)}" value="{e(value)}">'
        + (f'<div class="err" data-n="text">{e(error)}</div>' if error else "") + "</div>" for fid, label, value, error in fields)
    knobs = "".join(el("button", text, tag="button", id=bid, cls="go" if primary else "") + "&nbsp;&nbsp;"
                    for bid, text, primary in buttons)
    body = bar([], heading) + f'<div class="main" style="left:0;right:0;padding-inline:520px"><h1>{e(heading)}</h1>{rows}<div style="margin-top:26px">{knobs}</div></div>'
    return Page(id, "form", heading, f'<div dir="{"rtl" if rtl else "ltr"}">{body}</div>', ask, target, question,
                accept, reject)


def dashboard(id, heading, cards, head, rows, buttons, ask, target, question, accept, reject=(), rtl=False, kind="dashboard"):
    """cards: (id, name, value); buttons: (id, text)."""
    top = "".join(f'<div class="card" id="{cid}" data-n="text" aria-label="{e(name)} {e(value)}">{e(name)}<b>{e(value)}</b></div>'
                  for cid, name, value in cards)
    table = "<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" + "".join(
        f'<tr id="r{i}">' + "".join(f'<td data-n="text">{e(c)}</td>' for c in row) + "</tr>" for i, row in enumerate(rows)) + "</table>"
    knobs = "".join(el("button", text, tag="button", id=bid) + "&nbsp;&nbsp;" for bid, text in buttons)
    body = bar([], heading) + f'<div class="main" style="left:0;right:0;padding-inline:160px"><h1>{e(heading)}</h1><div style="margin-bottom:20px">{knobs}</div><div class="cards">{top}</div>{table}</div>'
    return Page(id, kind, heading, f'<div dir="{"rtl" if rtl else "ltr"}">{body}</div>', ask, target, question,
                accept, reject)


def files(id, folder, items, buttons, ask, target, question, accept, reject=(), nav=None):
    """items: (id, name, modified, kind, size)."""
    rows = "".join(f'<tr id="{fid}" data-n="row" aria-label="{e(name)}"><td>{e(name)}</td><td>{e(when)}</td><td>{e(kind)}</td><td>{e(size)}</td></tr>'
                   for fid, name, when, kind, size in items)
    knobs = "".join(el("button", text, tag="span", id=bid, cls="btn") for bid, text in buttons)
    body = (f'<div class="bar" style="height:52px;gap:8px">{knobs}</div>' + side(nav or ["Home", "Desktop", "Downloads", "Documents", "Pictures", "This PC"], 2)
            + f'<div class="main" style="top:52px;padding:16px 24px"><div style="margin-bottom:12px" data-n="text">{e(folder)}</div>'
              f'<table style="width:1400px"><tr><th>Name</th><th>Date modified</th><th>Type</th><th>Size</th></tr>{rows}</table></div>')
    return Page(id, "files", folder, body, ask, target, question, accept, reject)


WIN_NAV = ["System", "Bluetooth & devices", "Network & internet", "Personalization", "Apps", "Accounts",
           "Time & language", "Gaming", "Accessibility", "Privacy & security", "Windows Update"]

PAGES: list[Page] = [
    settings("set1", "System", WIN_NAV, 0,
             [("notif", "Notifications", "Alerts from apps and system", "on"), ("sound", "Sound", "Volume levels, output, input", "Open"),
              ("focus", "Focus", "Reduce distractions", "Start"), ("night", "Night light", "Warmer colours after sunset", "off"),
              ("storage", "Storage", "212 GB used of 475 GB", "Manage")],
             "وين أغيّر اللغة؟", "nav6", "كم مستخدم من التخزين؟", (r"212", r"ميتين\s*وا?اثن"), nav_ids={6: "nav6"}),
    settings("set2", "Bluetooth & devices", WIN_NAV, 1,
             [("bt", "Bluetooth", "Discoverable as DESK-07", "on"), ("add", "Devices", "Mouse, keyboard, headset", "Add device"),
              ("mouse", "Mouse", "Buttons, pointer speed", "Open"), ("touch", "Touchpad", "Taps, gestures", "Open"), ("usb", "USB", "Notifications, battery saver", "off")],
             "أبي أضيف سماعة جديدة، وين أضغط؟", "add", "وش اسم الجهاز اللي يطلع للبلوتوث؟", (r"DESK.?0?7", r"ديسك")),
    settings("set3", "Display", WIN_NAV, 0,
             [("hdr", "Use HDR", "Better brightness and colour", "off"), ("scale", "Scale", "Current scale: 125%", "Change"),
              ("res", "Display resolution", "Current: 1920 x 1080", "Change"), ("rate", "Refresh rate", "Current: 144 Hz", "Change"),
              ("multi", "Multiple displays", "Choose the presentation mode", "Open")],
             "وين أكبّر حجم الخط والأيقونات؟", "scale", "كم معدل تحديث الشاشة؟", (r"144", r"مية\s*وأ?ا?ربعة\s*وأ?ا?ربعين")),
    settings("set4", "الإشعارات", ["النظام", "البلوتوث", "الشبكة", "التخصيص", "التطبيقات", "الحسابات", "الوقت واللغة"], 0,
             [("all", "الإشعارات", "تنبيهات من التطبيقات والنظام", "on"), ("dnd", "عدم الإزعاج", "لا تظهر التنبيهات", "off"),
              ("lock", "على شاشة القفل", "إظهار التنبيهات", "on"), ("snd", "صوت التنبيه", "تشغيل صوت مع كل تنبيه", "on"), ("prio", "الأولوية", "3 تطبيقات مسموحة", "إدارة")],
             "طفّ الإشعارات كلها من وين؟", "all", "كم تطبيق مسموح له في الأولوية؟", (r"3|٣|ثلاث",), rtl=True),
    settings("set5", "Windows Update", WIN_NAV, 10,
             [("check", "Updates available", "Last checked: today, 9:14", "Install all"), ("pause", "Pause updates", "Up to 5 weeks", "Pause"),
              ("hist", "Update history", "KB5051987 failed, error 0x80070643", "View"), ("adv", "Advanced options", "Delivery, optional updates", "Open")],
             "وين أوقف التحديثات مؤقتًا؟", "pause", "وش رقم الخطأ حق التحديث اللي فشل؟", (r"0?x?80070643",)),
    editor("code1", "area.py", ["area.py", "main.py", "utils.py", "test_area.py"], '''
import math

def area(radius):
    return math.pi * radius ** 2

for size in range(1, 4):
    <<bug|pritn>>("area", area(size))
''', "$ python area.py\nTraceback (most recent call last):\n  File \"area.py\", line 7, in <module>\nNameError: name 'pritn' is not defined", "وش الغلط هنا؟ علّم لي عليه", "bug",
           "وش الغلط في الكود؟", (r"pritn", r"print")),
    editor("code2", "scores.py", ["scores.py", "data.json", "README.md"], '''
import json

def load(path):
    with open(path) as handle:
        return json.load(handle)

def average(scores):
    return sum(scores) / len(scores)

data = load("data.json")
print("average:", average(<<bug|data["score"]>>))
''', "$ python scores.py\nKeyError: 'score'\n\n$ cat data.json\n{\"scores\": [88, 92, 79], \"name\": \"quiz\"}", "وين السطر اللي يسبب الخطأ؟", "bug",
           "ليش يطلع KeyError؟", (r"scores",), status="Ln 11, Col 27"),
    editor("code3", "loop.py", ["loop.py", "main.py"], '''
def countdown(n):
    while n > 0:
        print(n)
        <<bug|n + 1>>
    print("done")

countdown(5)
''', "$ python loop.py\n5\n5\n5\n5\n^C KeyboardInterrupt", "وين المشكلة اللي تخلي الكود ما يوقف؟", "bug",
           "ليش الكود ما يوقف؟", (r"n\s*-?=\s*n?\s*-?\s*1", r"n\s*-\s*1", r"ما (?:يـ?|ت)?(?:تغي|نقص|قل|تنقص|ينقص|يتغي)", r"(?:يـ?نقص|ينقّص|تنقص|يقل|تقل|يتغي|تتغي|نقّص|تحديث)")),
    editor("code4", "server.js", ["server.js", "package.json", "routes.js"], '''
const express = require("express");
const app = express();

app.get("/", (req, res) => {
  res.send("hello");
});

app.listen(<<port|3000>>, () => {
  console.log("listening on 3000");
});
''', "$ node server.js\nError: listen EADDRINUSE: address already in use :::3000", "وين أغيّر المنفذ؟", "port",
           "ليش السيرفر ما اشتغل؟", (r"3000|المنفذ|البورت|port|مستخدم|محجوز|مشغول",), (r"express مو",)),
    editor("code5", "blink.ino", ["blink.ino", "config.h"], '''
const int LED = 2;

void setup() {
  pinMode(LED, <<mode|INPUT>>);
}

void loop() {
  digitalWrite(LED, HIGH);
  delay(500);
  digitalWrite(LED, LOW);
  delay(500);
}
''', "Compiling sketch...\nSketch uses 261413 bytes (19%) of program storage space.\nDone uploading. LED on pin 2 stays off.", "وش الشي الغلط اللي يخلي اللمبة ما تشتغل؟ أشّر عليه", "mode",
           "ليش اللمبة ما تشتغل؟", (r"OUTPUT", r"INPUT")),
    form("form1", "Create account", [("name", "Full name", "Sara Ahmed", ""), ("mail", "Email", "sara.ahmed@example", "Enter a valid email address"),
                                     ("pw", "Password", "••••••••••", ""), ("phone", "Phone", "", "")],
         [("cancel", "Cancel", False), ("create", "Create account", True)], "وش الخانة اللي فيها خطأ؟", "mail",
         "ليش ما قبل الإيميل؟", (r"\.com|كوم|ناقص|نهاية|امتداد|نطاق|دومين|domain|صحيح|صالح|غير مكتمل|مو كامل",)),
    form("form2", "Shipping address", [("city", "City", "Riyadh", ""), ("street", "Street", "King Fahd Rd", ""), ("zip", "Postal code", "123", "Postal code must be 5 digits"),
                                       ("notes", "Delivery notes", "", "")],
         [("back", "Back", False), ("pay", "Continue to payment", True)], "وين أكمل للدفع؟", "pay",
         "وش المشكلة في الرمز البريدي؟", (r"5|٥|خمس",)),
    form("form3", "تسجيل الدخول", [("user", "اسم المستخدم", "m.saleh", ""), ("pass", "كلمة المرور", "••••••", "كلمة المرور غير صحيحة، باقي لك محاولتان"), ("code", "رمز التحقق", "", "")],
         [("forgot", "نسيت كلمة المرور", False), ("login", "دخول", True)], "نسيت الباسوورد، وين أضغط؟", "forgot",
         "كم محاولة باقية لي؟", (r"محاولت|2|٢|ثنتين|اثنين|مرتين",), rtl=True),
    form("form4", "New event", [("title", "Title", "Team sync", ""), ("date", "Date", "2027-01-12", ""), ("start", "Start time", "15:30", ""), ("end", "End time", "15:00", "End time is before the start time"),
                                ("room", "Room", "B-204", "")],
         [("discard", "Discard", False), ("save", "Save event", True)], "وين أحفظ الموعد؟", "save",
         "ليش ما يحفظ الموعد؟", (r"قبل|النهاية|الانتهاء|end|15:00|١٥|الوقت",)),
    form("form5", "Payment", [("card", "Card number", "4242 4242 4242 4242", ""), ("exp", "Expiry", "09/25", "This card has expired"), ("cvc", "CVC", "•••", ""), ("holder", "Name on card", "S AHMED", "")],
         [("promo", "Add promo code", False), ("paynow", "Pay 189.00 SAR", True)], "عندي كود خصم، وين أحطه؟", "promo",
         "كم المبلغ اللي بيندفع؟", (r"189|مية\s*وتسعة\s*وثمانين",)),
    dashboard("dash1", "Sales overview", [("rev", "Revenue", "48,250 SAR"), ("orders", "Orders", "312"), ("ret", "Returns", "17"), ("conv", "Conversion", "2.9%")],
              ["Product", "Units", "Revenue"], [["USB-C hub", "94", "11,280"], ["Desk lamp", "61", "7,320"], ["Keyboard", "120", "21,600"], ["Webcam", "37", "8,050"]],
              [("export", "Export CSV"), ("range", "Last 30 days"), ("refresh", "Refresh")], "وين أنزّل البيانات كملف؟", "export",
              "وش أكثر منتج جاب إيراد؟", (r"Keyboard|كيبورد|لوحة", )),
    dashboard("dash2", "Server health", [("cpu", "CPU", "23%"), ("ram", "Memory", "91%"), ("disk", "Disk", "54%"), ("up", "Uptime", "12 days")],
              ["Service", "Status", "Port"], [["api", "running", "8080"], ["worker", "stopped", "-"], ["postgres", "running", "5432"], ["redis", "running", "6379"]],
              [("restart", "Restart worker"), ("logs", "View logs"), ("alerts", "Alerts (2)")], "وين أشوف السجلات؟", "logs",
              "وش الخدمة الواقفة؟", (r"worker|وركر",)),
    dashboard("dash3", "Energy", [("today", "Today", "18.4 kWh"), ("month", "This month", "402 kWh"), ("bill", "Expected bill", "96 SAR"), ("peak", "Peak hour", "14:00")],
              ["Room", "Device", "Power"], [["Kitchen", "Oven", "2100 W"], ["Living room", "AC", "1450 W"], ["Office", "PC", "310 W"], ["Hall", "Lights", "60 W"]],
              [("tariff", "Change tariff"), ("goal", "Set a goal"), ("share", "Share")], "أشّر لي على الفاتورة المتوقعة", "bill",
              "وش أكثر جهاز يسحب كهرب؟", (r"Oven|فرن",)),
    dashboard("dash4", "متابعة المشاريع", [("open", "مهام مفتوحة", "14"), ("late", "مهام متأخرة", "3"), ("done", "مكتملة", "41"), ("team", "أعضاء الفريق", "6")],
              ["المهمة", "المسؤول", "التسليم"], [["تصميم الواجهة", "نورة", "12 يناير"], ["اختبار الدفع", "خالد", "9 يناير"], ["كتابة التقرير", "ريم", "20 يناير"]],
              [("new", "مهمة جديدة"), ("filter", "تصفية"), ("print", "طباعة")], "وين أضيف مهمة؟", "new",
              "مين المسؤول عن اختبار الدفع؟", (r"خالد",), rtl=True),
    dashboard("dash5", "Course results", [("avg", "Class average", "74.6"), ("top", "Highest", "98"), ("low", "Lowest", "41"), ("abs", "Absent", "2")],
              ["Student", "Quiz", "Final", "Grade"], [["Alaa", "18", "71", "B+"], ["Huda", "20", "78", "A+"], ["Majed", "11", "30", "F"], ["Reem", "16", "65", "B"]],
              [("curve", "Apply curve"), ("mail2", "Email students"), ("pdf", "Print report")], "أبي أرسل للطلاب، وين؟", "mail2",
              "مين اللي رسب؟", (r"Majed|ماجد",)),
    files("file1", "This PC > Downloads", [("f1", "report_final.docx", "12/20/2026 4:12 PM", "Word document", "184 KB"), ("f2", "setup_arduino.exe", "12/22/2026 9:40 AM", "Application", "146 MB"),
                                           ("f3", "photo_034.jpg", "12/18/2026 7:05 PM", "JPG file", "3.1 MB"), ("f4", "budget_2027.xlsx", "12/24/2026 1:33 PM", "Excel sheet", "56 KB"), ("f5", "notes.txt", "11/30/2026 8:20 AM", "Text document", "2 KB")],
          [("newf", "New"), ("cut", "Cut"), ("copy", "Copy"), ("rename", "Rename"), ("del", "Delete"), ("sort", "Sort"), ("view", "View")], "وين ملف الميزانية؟", "f4",
          "وش أكبر ملف هنا؟", (r"setup|arduino|أردوينو|اردوينو",)),
    files("file2", "Documents > Projects > robot", [("f1", "firmware", "12/25/2026 6:01 PM", "File folder", ""), ("f2", "chassis_v3.step", "12/19/2026 2:20 PM", "STEP file", "8.4 MB"), ("f3", "wiring.pdf", "12/11/2026 10:02 AM", "PDF file", "1.2 MB"),
                                                    ("f4", "bom.csv", "12/23/2026 5:47 PM", "CSV file", "9 KB"), ("f5", "readme.md", "12/25/2026 6:03 PM", "Markdown", "4 KB")],
          [("newf", "New"), ("copy", "Copy"), ("rename", "Rename"), ("share", "Share"), ("del", "Delete"), ("sort", "Sort")], "أبي أغيّر اسم الملف، وين أضغط؟", "rename",
          "كم حجم ملف wiring؟", (r"1\.2|١[.٫]٢|واحد",)),
    files("file3", "Pictures > Trip", [("f1", "DSC_1001.jpg", "10/02/2026", "JPG file", "6.0 MB"), ("f2", "DSC_1002.jpg", "10/02/2026", "JPG file", "5.7 MB"), ("f3", "DSC_1002 (1).jpg", "10/02/2026", "JPG file", "5.7 MB"),
                                       ("f4", "video_01.mp4", "10/03/2026", "MP4 video", "412 MB"), ("f5", "map.png", "10/01/2026", "PNG file", "700 KB")],
          [("newf", "New"), ("copy", "Copy"), ("del", "Delete"), ("sort", "Sort"), ("view", "View")], "أي ملف مكرر؟ علّم عليه", "f3",
          "كم حجم الفيديو؟", (r"412|أربعمية",)),
    files("file4", "Downloads > invoices", [("f1", "INV-2041.pdf", "12/02/2026", "PDF file", "88 KB"), ("f2", "INV-2042.pdf", "12/09/2026", "PDF file", "91 KB"), ("f3", "INV-2043.pdf", "12/16/2026", "PDF file", "90 KB"), ("f4", "INV-2045.pdf", "12/23/2026", "PDF file", "87 KB")],
          [("newf", "New"), ("copy", "Copy"), ("paste", "Paste"), ("del", "Delete"), ("sort", "Sort"), ("view", "View")], "أشّر على آخر فاتورة نزلت", "f4",
          "وش رقم الفاتورة الناقصة؟", (r"2044",)),
    files("file5", "This PC > Desktop", [("f1", "main.py", "12/26/2026 11:15 PM", "Python file", "6 KB"), ("f2", "main_old.py", "12/01/2026 3:00 PM", "Python file", "5 KB"), ("f3", "screens", "12/20/2026 1:10 PM", "File folder", ""), ("f4", "todo.txt", "12/26/2026 8:44 AM", "Text document", "1 KB")],
          [("newf", "New"), ("copy", "Copy"), ("rename", "Rename"), ("del", "Delete"), ("sort", "Sort"), ("view", "View")], "وين زر الحذف؟", "del",
          "أي ملف تعدّل آخر شي؟", (r"main\.py|main|مين",), (r"todo", r"main_old\S* (?:هو )?(?:آخر|الأحدث)")),
    settings("mix1", "إعدادات الحساب", ["الملف الشخصي", "الأمان", "الفواتير", "API Keys", "Webhooks", "اللغة"], 1,
             [("tfa", "التحقق بخطوتين", "Two-factor authentication", "off"), ("ses", "الجلسات النشطة", "4 أجهزة", "عرض"), ("pwd", "كلمة المرور", "آخر تغيير قبل 90 يوم", "تغيير"), ("del", "حذف الحساب", "لا يمكن التراجع", "حذف")],
             "وين مفاتيح الـ API؟", "nav3", "متى آخر مرة تغيّرت كلمة المرور؟", (r"90|٩٠|تسعين|ثلاث(?:ة)? (?:شهور|أشهر)",), rtl=True, nav_ids={3: "nav3"}),
    dashboard("mix2", "متجر الإلكترونيات", [("c1", "ESP32 DevKit", "39 ريال"), ("c2", "Arduino Uno R4", "145 ريال"), ("c3", "Raspberry Pi 5", "389 ريال"), ("c4", "حساس حرارة DHT22", "28 ريال")],
              ["الطلب", "الحالة", "المبلغ"], [["#5521", "تم التوصيل", "184 ريال"], ["#5530", "قيد الشحن", "67 ريال"], ["#5534", "ملغي", "389 ريال"]],
              [("cart", "السلة (2)"), ("track", "تتبع الشحنة"), ("help", "المساعدة")], "وين أشوف شحنتي وين وصلت؟", "track",
              "وش أرخص قطعة؟", (r"DHT|حساس",), rtl=True, kind="mixed"),
    form("mix3", "إرسال رسالة", [("to", "إلى", "support@example.com", ""), ("subj", "الموضوع", "Invoice #2044 missing", ""), ("cc", "نسخة CC", "", ""), ("att", "المرفقات", "INV-2043.pdf (90 KB)", "المرفق لا يطابق رقم الفاتورة في الموضوع")],
         [("draft", "حفظ كمسودة", False), ("sendb", "إرسال", True)], "ما أبي أرسلها الحين، وين أحفظها؟", "draft",
         "وش المشكلة في المرفق؟", (r"2043|2044|يطابق|غير الفاتورة|مختلف|رقم",), rtl=True),
    editor("mix4", "translate.py", ["translate.py", "ar.json", "en.json"], '''
import json

messages = json.load(open("ar.json", encoding=<<enc2|"ascii">>))

def say(key):
    return messages.get(key, key)

print(say("welcome"))   # مرحبا بك
''', "$ python translate.py\nUnicodeDecodeError: 'ascii' codec can't decode byte 0xd9 in position 15\n\nar.json: {\"welcome\": \"مرحبا بك\"}", "وش الكلمة اللي لازم أغيّرها عشان يقرأ العربي؟", "enc2",
           "كيف أصلح الخطأ؟", (r"utf.?8|يو تي إف",)),
    dashboard("mix5", "لوحة الروبوت - Robot panel", [("bat", "البطارية Battery", "37%"), ("spd", "السرعة Speed", "0.4 m/s"), ("tmp", "الحرارة Temp", "61°C"), ("mode", "الوضع Mode", "Manual")],
              ["المحرك Motor", "التيار Current", "الحالة"], [["Left", "1.2 A", "OK"], ["Right", "3.8 A", "Overload"], ["Arm", "0.3 A", "OK"]],
              [("auto", "تشغيل تلقائي Auto"), ("stop", "إيقاف الطوارئ STOP"), ("cal", "معايرة Calibrate")], "لو صار شي خطير وش أضغط؟", "stop",
              "أي محرك فيه مشكلة؟", (r"Right|اليمين|الأيمن|يمين",), rtl=True, kind="mixed"),
]

_COLLECT = """JSON.stringify({els:[...document.querySelectorAll('[data-n]')].map(n=>{const r=n.getBoundingClientRect();
return {role:n.dataset.n,id:n.id,name:(n.getAttribute('aria-label')||n.innerText||'').trim(),box:[r.left,r.top,r.right,r.bottom]}}),
boxes:Object.fromEntries([...document.querySelectorAll('[id]')].map(n=>{const r=n.getBoundingClientRect();return [n.id,[r.left,r.top,r.right,r.bottom]]}))})"""


def document(page: Page) -> str:
    return f'<!doctype html><html><head><meta charset="utf-8"><title>{e(page.title)}</title><style>{CSS}</style></head><body>{page.body}</body></html>'


async def _shoot(pages: list[Page], out: Path, port: int) -> list[Shot]:
    import httpx
    import websockets
    async with httpx.AsyncClient() as client:
        for _ in range(80):
            try:
                tabs = (await client.get(f"http://127.0.0.1:{port}/json")).json()
                url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                break
            except (httpx.HTTPError, StopIteration):
                await asyncio.sleep(0.1)
        else:
            raise RuntimeError("Edge did not start")
    shots: list[Shot] = []
    async with websockets.connect(url, max_size=None) as ws:
        number = 0

        async def call(method: str, **params):
            nonlocal number
            number += 1
            await ws.send(json.dumps({"id": number, "method": method, "params": params}))
            while True:
                answer = json.loads(await ws.recv())
                if answer.get("id") == number:
                    return answer.get("result", {})

        await call("Emulation.setDeviceMetricsOverride", width=SIZE[0], height=SIZE[1], deviceScaleFactor=1, mobile=False)
        frame = (await call("Page.getFrameTree"))["frameTree"]["frame"]["id"]
        for page in pages:
            await call("Page.setDocumentContent", frameId=frame, html=document(page))
            await call("Runtime.evaluate", expression="document.fonts.ready.then(()=>1)", awaitPromise=True)
            found = json.loads((await call("Runtime.evaluate", expression=_COLLECT))["result"]["value"])
            png = out / f"{page.id}.png"
            png.write_bytes(base64.b64decode((await call("Page.captureScreenshot", format="png"))["data"]))
            if page.target not in found["boxes"]:
                raise ValueError(f"{page.id}: target {page.target} is not on the page")
            shots.append(Shot(page, png, found["els"], found["boxes"]))
    return shots


class Window:
    """One private Edge window over the whole screen that shows the generated pages, one after the other. For the real
    path: a real grab and the real element tree. It is refused when another window is in front."""

    def __init__(self) -> None:
        self._profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self._edge: subprocess.Popen | None = None
        self._ws = None
        self._number = 0
        self._pages = {page.id: page for page in PAGES}

    async def open(self) -> None:
        import socket

        import httpx
        import websockets
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self._edge = subprocess.Popen([EDGE, "--kiosk", "about:blank", "--edge-kiosk-type=fullscreen", f"--remote-debugging-port={port}",
                                       f"--user-data-dir={self._profile.name}", "--no-first-run", "--force-device-scale-factor=1",
                                       # it may open behind another window, and a covered window never draws
                                       "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        async with httpx.AsyncClient() as client:
            for _ in range(100):
                try:
                    tabs = (await client.get(f"http://127.0.0.1:{port}/json")).json()
                    url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
                    break
                except (httpx.HTTPError, StopIteration):
                    await asyncio.sleep(0.1)
            else:
                raise RuntimeError("Edge did not start")
        self._ws = await websockets.connect(url, max_size=None)
        self._frame = (await self._call("Page.getFrameTree"))["frameTree"]["frame"]["id"]

    async def _call(self, method: str, **params) -> dict:
        self._number += 1
        await self._ws.send(json.dumps({"id": self._number, "method": method, "params": params}))
        while True:
            answer = json.loads(await self._ws.recv())
            if answer.get("id") == self._number:
                return answer.get("result", {})

    async def show(self, page_id: str) -> dict[str, list[float]]:
        """Shows the page and returns the boxes that it has on this real screen."""
        page = self._pages[page_id]
        await self._call("Page.setDocumentContent", frameId=self._frame, html=document(page))
        await self._call("Page.bringToFront")
        await self._call("Runtime.evaluate", expression="document.fonts.ready.then(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))",
                         awaitPromise=True)
        await asyncio.sleep(0.4)
        if not await asyncio.to_thread(self._in_front, page.title):              # it waits, and the loop is being measured
            raise RuntimeError("the test page is not the front window, so nothing is captured")
        return json.loads((await self._call("Runtime.evaluate", expression=_COLLECT))["result"]["value"])["boxes"]

    def _in_front(self, title: str) -> bool:
        """Windows does not let a new program take the front by itself, so our own window is minimised and restored."""
        import ctypes
        import time
        from ctypes import wintypes
        user32, ours = ctypes.windll.user32, []
        user32.GetForegroundWindow.restype = wintypes.HWND

        def name(window) -> str:
            text = ctypes.create_unicode_buffer(300)
            user32.GetWindowTextW(wintypes.HWND(window), text, 300)
            return text.value.lstrip("\u202a\u202b\u200e\u200f")       # Edge begins its title with a direction mark

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(window, _):
            if user32.IsWindowVisible(wintypes.HWND(window)) and name(window).startswith(title):
                ours.append(window)
            return True
        for _ in range(3):
            if name(user32.GetForegroundWindow() or 0).startswith(title):
                return True
            ours.clear()
            user32.EnumWindows(each, 0)
            for window in ours[:1]:
                user32.ShowWindow(wintypes.HWND(window), 6)
                user32.ShowWindow(wintypes.HWND(window), 9)
                # An open panel of Windows (volume, network) keeps the front from a program that only asks. Sharing its input queue is allowed.
                ours_now, theirs = ctypes.windll.kernel32.GetCurrentThreadId(), user32.GetWindowThreadProcessId(wintypes.HWND(user32.GetForegroundWindow() or 0), None)
                user32.AttachThreadInput(ours_now, theirs, True)
                user32.BringWindowToTop(wintypes.HWND(window))
                user32.SetForegroundWindow(wintypes.HWND(window))
                user32.AttachThreadInput(ours_now, theirs, False)
            time.sleep(0.6)
        return False

    async def close(self) -> None:
        if self._ws is not None:
            try:
                await asyncio.wait_for(self._call("Browser.close"), 2)
            except Exception:  # noqa: BLE001 - it closes the socket before it answers, or never answers
                pass
        if self._edge is not None:
            try:
                await asyncio.to_thread(self._edge.wait, 3)
            except subprocess.TimeoutExpired:
                self._edge.kill()                 # the window must never stay on his screen
        self._profile.cleanup()


def make_screens(out: Path, pages: list[Page] | None = None) -> list[Shot]:
    """Render the pages in a private headless Edge and save the pictures under `out`."""
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        import socket
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        edge = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                                 "--no-first-run", "--hide-scrollbars", "--force-device-scale-factor=1", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            shots = asyncio.run(_shoot(pages or PAGES, out, port))
        finally:
            edge.terminate()
            edge.wait(10)
    (out / "screens.json").write_text(json.dumps(
        [{**asdict(s.page), "body": "", "elements": s.elements, "boxes": s.boxes} for s in shots], ensure_ascii=False, indent=1), encoding="utf-8")
    return shots


if __name__ == "__main__":
    import sys
    done = make_screens(Path(sys.argv[1]))
    print(len(done), "screens")
