"""Run the actual async message handler against explicit scripted service fixtures.

No Telegram or AI requests, external messages, user files or real credentials.
The translations are supplied test responses, not a model-quality evaluation.
"""
import argparse
import asyncio
from html import escape
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
with patch("dotenv.load_dotenv"), patch.dict(os.environ, {
    "TELEGRAM_BOT_TOKEN":"","OPENAI_API_KEY":"","OPENROUTER_API_KEY":"",
    "ALLOWED_USERS":"","ALLOWED_CHANNELS":"","ALLOWED_GROUPS":""
}):
    import bot
    import settings


async def run_case(name, supplied, fields, authorized=True, fail=False):
    trace=[]
    replies=[]
    async def translate(text):
        trace.append("translation adapter")
        if fail:
            raise RuntimeError("scripted upstream outage")
        return {"Hello, the report is ready.":"سلام، گزارش آماده است.",
                "Inspection complete.":"بازرسی تکمیل شد.",
                "The next shift starts at eight.":"شیفت بعدی ساعت هشت شروع می‌شود."}[text]
    async def transcribe(data):
        trace.append("transcription adapter")
        assert data.getvalue()==b"fixture"
        return "The next shift starts at eight."
    async def download():
        trace.append("download fixture bytes")
        return bytearray(b"fixture")
    async def get_file(_file_id):
        trace.append("get file")
        return NS(download_as_bytearray=download)
    async def reply(text):
        replies.append(text)
    message=NS(chat=NS(type="private",id=101),from_user=NS(id=101 if authorized else 102),
               text=None,caption=None,voice=None,audio=None,reply_text=reply)
    for k,v in fields.items():
        setattr(message,k,v)
    context=NS(application=NS(bot_data={"service":NS(translate_text=translate,transcribe_audio=transcribe)}),
               bot=NS(get_file=get_file))
    with patch.multiple(settings,ALLOWED_USERS=[101],ALLOWED_CHANNELS=[],ALLOWED_GROUPS=[]):
        await bot.handle_message(NS(effective_message=message),context)
    return {"case":name,"input":supplied,"authorized":authorized,"adapter_calls":trace,"replies":replies}


async def execute():
    rows=[
        await run_case("Text message","Hello, the report is ready.",{"text":"Hello, the report is ready."}),
        await run_case("Photo caption","Inspection complete.",{"caption":"Inspection complete."}),
        await run_case("Voice workflow","Scripted seven-byte audio fixture, not speech",{"voice":NS(file_id="fixture",file_size=7)}),
        await run_case("Unauthorized message","Fictional unauthorized text",{"text":"Do not forward"},authorized=False),
        await run_case("Oversized audio","Declared 21 MiB",{"voice":NS(file_id="fixture",file_size=21*1024*1024)}),
        await run_case("Service unavailable","Hello, the report is ready.",{"text":"Hello, the report is ready."},fail=True),
    ]
    assert rows[0]["replies"]==["سلام، گزارش آماده است."]
    assert rows[1]["adapter_calls"]==["translation adapter"]
    assert rows[2]["adapter_calls"]==["get file","download fixture bytes","transcription adapter","translation adapter"]
    assert rows[3]["replies"]==[] and rows[3]["adapter_calls"]==[]
    assert rows[4]["adapter_calls"]==[] and "20 MB" in rows[4]["replies"][0]
    assert rows[5]["replies"]==["Translation failed. Please try again later."]
    return {"scope":"Actual handler execution with scripted adapters. No live model translation or real Telegram messages.",
            "cases":rows}


def build(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    report=asyncio.run(execute())
    (output/"walkthrough.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    cards=[]
    for row in report["cases"]:
        trace=" → ".join(row["adapter_calls"]) or "No adapter call"
        response="".join('<p class="reply" dir="auto">'+escape(v)+'</p>' for v in row["replies"]) or '<p class="blocked">No reply; denied by allowlist.</p>'
        cards.append('<article><h2>'+escape(row["case"])+'</h2><p class="small">Fixture input</p><p class="input">'+escape(row["input"])+'</p>'
                     +'<p class="small">Observed handler path</p><p class="trace">'+escape(trace)+'</p><p class="small">Actual reply to fixture</p>'+response+'</article>')
    css="""*{box-sizing:border-box}body{margin:0;background:#f0f5f8;color:#17344b;font:15px/1.5 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:26px 24px}header{background:#dcebf5;padding:24px;border-radius:12px}
h1{font-size:clamp(28px,4vw,40px);margin:7px 0 3px;line-height:1.15}h2{font-size:17px;margin:0 0 12px}.eyebrow{font-size:12px;letter-spacing:1.6px;font-weight:700;color:#346b8a}
p{margin:6px 0}.notice{margin:15px 0;background:#fff2da;border-left:4px solid #b07827;padding:12px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px}article{background:white;border:1px solid #d6e0e8;border-radius:10px;padding:17px}
.small{font-size:12px;color:#577286;font-weight:650;margin-top:12px}.input{background:#edf4f9;padding:9px;border-radius:7px}.trace{font-size:13px}
.reply{background:#dff0e4;color:#214e38;padding:10px;border-radius:7px}.blocked{background:#f4e3e1;color:#743d37;padding:10px;border-radius:7px}
footer{font-size:12px;color:#577286;margin-top:18px}a{color:#235d83}@media(max-width:750px){main{padding:12px}.grid{grid-template-columns:1fr}header{padding:18px}}"""
    html='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Translation bot / handler walkthrough</title><style>'+css+'</style><body><main><header><div class="eyebrow">ASYNC MESSAGE PROCESSING / OFFLINE WALKTHROUGH</div><h1>From message to Persian reply</h1><p>Six executions of the maintained handler, including access and failure boundaries.</p></header><div class="notice">Scripted responses and fictional message objects. This is not a Telegram screenshot or a live translation benchmark.</div><div class="grid">'+"".join(cards)+'</div><footer><a href="walkthrough.json">Machine-readable execution trace</a> · No external requests or personal messages.</footer></main></body></html>'
    (output/"walkthrough.html").write_text(html,encoding="utf-8")
    print("TRANSLATOR_WALKTHROUGH",json.dumps({"cases":len(report["cases"]),"unauthorized_calls":0,"oversize_calls":0},ensure_ascii=False))
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    build(parser.parse_args().output)
