import json
from appkit import CONFIG, ROOT, SECTIONS, Problem, request_json
from secrets_local import key
from storage.db import digest

HOSTS = {"deepseek":"https://api.deepseek.com","openai":"https://api.openai.com","openrouter":"https://openrouter.ai/api"}
MODEL = CONFIG["model"]
PROMPT = (ROOT / "prompts/board.txt").read_text()
SIGNAL_PROMPT = (ROOT / "prompts/radar.txt").read_text()
CATEGORIES = ("competitor","pricing","format","other")

def call(system, content, limit):
    token = key("model")
    if not token:
        raise Problem("请先在接口设置中保存模型密钥。")
    result = request_json(HOSTS[MODEL["provider"]],"/v1/chat/completions",token,{
        "model":MODEL["name"], "response_format":{"type":"json_object"}, "max_tokens":limit,
        "messages":[{"role":"system","content":system},{"role":"user","content":json.dumps(content,ensure_ascii=False)}]})
    try:
        data = json.loads(result["choices"][0]["message"]["content"])
        if not isinstance(data,dict):
            raise ValueError()
        return data
    except (ValueError,KeyError,IndexError,TypeError):
        raise Problem("模型未返回合规的结构化结果，已取得的证据可继续使用。") from None

def query(topic):
    if topic.isascii():
        return topic[:160]
    data = call("把用户话题转为简短的英文社媒检索短语。只返回 JSON，字段 query。",topic[:500],120)
    phrase = data.get("query")
    if not isinstance(phrase,str) or not phrase.strip() or not phrase.isascii():
        raise Problem("未生成有效英文检索词。可以直接填写英文检索词再搜索。")
    return phrase.strip()[:160]

def findings(rows, allowed, cap, extra=()):
    """只保留引用了真实证据编号的判断；extra 里的可选文字字段一并保留。"""
    output = []
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,dict) or not isinstance(row.get("text"),str) or not isinstance(row.get("refs"),list):
            continue
        refs = list(dict.fromkeys(i for i in row["refs"] if isinstance(i,str) and i in allowed))
        if refs and row["text"].strip():
            item = {"text":row["text"].strip()[:1000],"refs":refs}
            for name in extra:
                value = row.get(name)
                if isinstance(value,str) and value.strip():
                    item[name] = value.strip()[:300]
            output.append(item)
    return output[:cap]

def analyze(title, question, items, fresh):
    sample = list(items.values())[-CONFIG["evidence_per_analysis"]:]
    allowed = {e["id"] for e in sample}
    material = [{k:e.get(k) for k in ("id","platform","title","quote","published","context")} for e in sample]
    result = call(PROMPT,{"想法":title,"本轮问题":question,"本轮新增编号":fresh,"资料":material},3400)
    sections = result.get("sections")
    if not isinstance(sections,dict):
        raise Problem("模型未返回四格白板。")
    board = {k:findings(sections.get(k),allowed,2,("falsify","next_step") if k=="hypotheses" else ()) for k in SECTIONS}
    if not any(board.values()):
        raise Problem("模型未给出可追溯的判断。已保留材料，可补录资料后重算。")
    category = result.get("category")
    gaps = [g.strip()[:200] for g in result.get("gaps") if isinstance(g,str) and g.strip()] \
        if isinstance(result.get("gaps"),list) else []
    return {"sections":board,"leads":findings(result.get("leads"),allowed,4),
            "topic":findings(result.get("topic"),allowed,4),
            "category":category if category in CATEGORIES else "other",
            "gaps":gaps[:3],"model":MODEL["name"],"template":digest(PROMPT)}

def signals(topic, items, cap=6):
    sample = list(items.values())[-CONFIG["evidence_per_analysis"]:]
    allowed = {e["id"] for e in sample}
    material = [{k:e.get(k) for k in ("id","platform","title","quote","published","context")} for e in sample]
    result = call(SIGNAL_PROMPT,{"话题":topic,"资料":material},2600)
    cards = []
    for row in result.get("cards") if isinstance(result.get("cards"),list) else []:
        if not isinstance(row,dict) or not isinstance(row.get("text"),str) or not row["text"].strip():
            continue
        refs = list(dict.fromkeys(i for i in (row.get("refs") or []) if isinstance(i,str) and i in allowed))
        if not refs:
            continue
        pitch = row.get("pitch")
        cards.append({"text":row["text"].strip()[:600],
                      "pitch":pitch.strip()[:600] if isinstance(pitch,str) else "",
                      "refs":refs})
    if not cards:
        raise Problem("模型未给出可追溯的信号卡。已保留本轮原话，可换个话题或视角再试。")
    return {"cards":cards[:cap],"model":MODEL["name"],"template":digest(SIGNAL_PROMPT)}
