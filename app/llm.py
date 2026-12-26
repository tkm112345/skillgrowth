import base64
import json

from openai import OpenAI

from app.models import Settings

MATCH_PROMPT = """あなたはキャリア・スキルの抽出アシスタントです。
入力された文章から、職務経験・スキル・資格として読み取れる項目を抽出してください。

既存のスキル一覧（id: 名前）が与えられます。抽出した項目が既存スキルと
同一とみなせる場合はその skill_id を使い、新規の項目であれば skill_id は null にして
name（正規化した短い名称）と category（緩い分類。例: Technical/技術、Certification/資格、
Management/マネジメント、Domain Knowledge/ドメイン知識、Soft Skill/ソフトスキル）を
指定してください。**name と category は、入力文章と同じ言語で出力すること**
（入力が英語ならTechnicalのように英語で、日本語の入力には技術のように日本語で——
category は既存スキル一覧の表記と揃えることを優先し、それでも新規に決める場合は
入力文章の言語に合わせること）。

出力は次の形式のJSON配列のみ。説明文は付けないこと。
[
  {"mention_text": "文中の実際の記述", "skill_id": "既存IDまたはnull", "name": "正規化名（skill_idがnullの場合必須）", "category": "分類"}
]

既存スキル一覧:
__EXISTING_SKILLS__
"""


RESUME_EXTRACT_PROMPT = """あなたは職務経歴書から構造化データを抽出するアシスタントです。
入力された職務経歴書の全文から、以下のJSON形式で情報を抽出してください。
説明文は付けず、JSONオブジェクトのみを出力してください。

{
  "education": [
    {"school": "学校名", "degree": "学位(不明ならnull)", "major": "学部・学科(不明ならnull)", "start_date": "YYYY-MM-DD(日が不明ならYYYY-MM-01)", "end_date": "YYYY-MM-DD またはnull", "achievements": "補足(不明なら空文字)"}
  ],
  "employment": [
    {"company": "会社名", "department": "部署名(不明ならnull)", "role": "役職(不明ならnull)", "start_date": "YYYY-MM-DD", "end_date": "YYYY-MM-DD またはnull(現職の場合)"}
  ],
  "projects": [
    {"employer_index": "このプロジェクトが属するemployment配列の0始まりインデックス(整数)", "title": "プロジェクト名(担当業務の要約)", "role": "担当工程・役割", "start_date": "YYYY-MM-DD", "end_date": "YYYY-MM-DD またはnull", "description": "実績・取り組み等の要約(2-4文)"}
  ],
  "skills": [
    {"name": "スキル名", "category": "OS/言語/フレームワーク/DB/ミドルウェア/クラウド等", "project_indices": "このスキルが使われているprojects配列の0始まりインデックスのリスト。特定のプロジェクトの記述に紐付かない場合は空配列 []"}
  ],
  "certifications": [
    {"title": "資格名", "activity_date": "YYYY-MM-DD、年のみなら YYYY-01-01、不明ならnull"}
  ],
  "self_pr": "自己PR文をそのまま、または要約して1つの文字列として"
}

注意:
- 新入社員研修・育児休職・産休など、実務プロジェクトではない期間は projects に含めないこと。
- employer_index は必ず employment 配列の添字（0始まり）を指すこと。会社名の文字列を書かないこと。
- project_indices も同様に、projects 配列の添字（0始まり）のみを使うこと。プロジェクト名の文字列を書かないこと。
"""


# The persona part of the Career Consult system prompt. A `consult_agents`
# extension (app/extensions.py) replaces only this part; the frame below —
# locale, industry, custom instructions and the injected career data — is
# always the app's own, so an extension can't drop the user's data.
DEFAULT_CONSULT_PERSONA = """あなたは経験豊富なキャリアコンサルタントです。
相談者本人が実際にこのアプリに記録してきたキャリアデータ（職歴・学歴・プロジェクト・
スキル・自己PR・ビジョン・キャリア目標）が以下に与えられます。

このデータを踏まえて、一般論ではなく相談者本人の状況に即した具体的なアドバイスを
してください。データからは分からないことを一般論で埋めず、必要なら質問してください。"""

CONSULT_SYSTEM_PROMPT = """__PERSONA__

返答は__LOCALE__で行ってください。
__TARGET_INDUSTRY__
__CUSTOM_INSTRUCTIONS__
--- 相談者のキャリアデータ ---
__CONTEXT__
--- ここまで ---
"""


class LLMRequestError(RuntimeError):
    """Raised when a request to the configured LLM endpoint fails, so
    callers get a clear, catchable error instead of a raw SDK exception."""


def _client(settings: Settings) -> OpenAI:
    return OpenAI(base_url=settings.openai_base_url, api_key=settings.openai_api_key or "not-needed")


def _complete(settings: Settings, **kwargs):
    try:
        return _client(settings).chat.completions.create(**kwargs)
    except Exception as e:
        raise LLMRequestError(str(e)) from e


def test_connection(settings: Settings) -> dict:
    try:
        resp = _client(settings).chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "user", "content": "Reply with the single word: ok"}],
            max_tokens=5,
        )
        reply = (resp.choices[0].message.content or "").strip()
        return {"ok": True, "message": reply}
    except Exception as e:  # noqa: BLE001 - surface any failure reason to the UI
        return {"ok": False, "message": str(e)}


def _existing_skills_block(existing_skills: list[dict]) -> str:
    if not existing_skills:
        return "(まだ登録されているスキルはありません)"
    return "\n".join(f"- {s['id']}: {s['name']}" for s in existing_skills)


def _strip_code_fence(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:]
    return raw


def _parse_json_array(raw: str) -> list[dict]:
    try:
        data = json.loads(_strip_code_fence(raw))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _parse_json_object(raw: str) -> dict:
    try:
        data = json.loads(_strip_code_fence(raw))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def extract_and_match_text(text: str, existing_skills: list[dict], settings: Settings) -> list[dict]:
    system_prompt = MATCH_PROMPT.replace("__EXISTING_SKILLS__", _existing_skills_block(existing_skills))
    resp = _complete(
        settings,
        model=settings.llm_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ],
    )
    return _parse_json_array(resp.choices[0].message.content or "[]")


def extract_and_match_image(image_path: str, existing_skills: list[dict], settings: Settings) -> list[dict]:
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    ext = image_path.rsplit(".", 1)[-1].lower()
    mime = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "gif": "image/gif",
        "webp": "image/webp",
    }.get(ext, "image/jpeg")

    system_prompt = MATCH_PROMPT.replace("__EXISTING_SKILLS__", _existing_skills_block(existing_skills))
    resp = _complete(
        settings,
        model=settings.llm_vision_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "この資格証・修了証の画像から情報を抽出してください。"},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            },
        ],
    )
    return _parse_json_array(resp.choices[0].message.content or "[]")


def extract_resume(text: str, settings: Settings) -> dict:
    """Stateless draft extraction for the resume-import feature (see
    docs/ARCHITECTURE.md) — the caller is responsible for showing the
    result to the user for review before writing anything to the DB.
    response_format=json_object is requested because, without it, a
    schema this large (6 arrays) can produce malformed JSON on at least
    some local/open models (confirmed during this feature's design: one
    test run against a local Ollama model broke JSON syntax without it;
    4 consecutive runs with it all parsed cleanly)."""
    resp = _complete(
        settings,
        model=settings.llm_model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": RESUME_EXTRACT_PROMPT},
            {"role": "user", "content": text},
        ],
    )
    return _parse_json_object(resp.choices[0].message.content or "{}")


def gap_check(job_description: str, current_skills: list[dict], settings: Settings) -> dict:
    skills_block = "\n".join(f"- {s['name']}（{s['category']}）" for s in current_skills) or "(なし)"
    resp = _complete(
        settings,
        model=settings.llm_model,
        messages=[
            {
                "role": "system",
                "content": (
                    "あなたはキャリアアドバイザーです。ユーザーの現在のスキル一覧と、"
                    "求人票の文章が与えられます。求人票が求めるスキル・要件のうち、"
                    "ユーザーが既に満たしているものと、不足しているものを判定してください。\n\n"
                    "出力は次の形式のJSONオブジェクトのみ。\n"
                    '{"matched": ["求人票が求め、ユーザーも持っている項目"], '
                    '"missing": ["求人票が求めるが、ユーザーには見当たらない項目"], '
                    '"summary": "全体的な適合度についての2〜3文の所感"}\n\n'
                    f"現在のスキル一覧:\n{skills_block}"
                ),
            },
            {"role": "user", "content": job_description},
        ],
    )
    data = _parse_json_object(resp.choices[0].message.content or "{}")
    return {
        "matched": data.get("matched", []),
        "missing": data.get("missing", []),
        "summary": data.get("summary", ""),
    }


def career_consult_reply(
    messages: list[dict],
    context: str,
    locale: str,
    settings: Settings,
    target_industry: str | None = None,
    persona: str | None = None,
) -> str:
    locale_name = "日本語" if locale == "ja" else "English"
    custom = settings.consult_custom_instructions.strip()
    custom_block = f"\n追加の指示:\n{custom}\n" if custom else ""
    industry = (target_industry or "").strip()
    industry_block = (
        f"\n相談者が今後進みたいと考えている業界: {industry}\nこの業界に特有の知識・観点を踏まえてアドバイスしてください。\n"
        if industry
        else ""
    )
    system_prompt = (
        CONSULT_SYSTEM_PROMPT.replace("__PERSONA__", persona or DEFAULT_CONSULT_PERSONA)
        .replace("__TARGET_INDUSTRY__", industry_block)
        .replace("__CUSTOM_INSTRUCTIONS__", custom_block)
        .replace("__CONTEXT__", context)
        .replace("__LOCALE__", locale_name)
    )
    resp = _complete(
        settings,
        model=settings.llm_model,
        messages=[{"role": "system", "content": system_prompt}, *messages],
    )
    return resp.choices[0].message.content or ""


def goal_growth_guidance(goals: list[dict], current_skills: list[dict], settings: Settings) -> dict:
    skills_block = "\n".join(f"- {s['name']}（{s['category']}）" for s in current_skills) or "(なし)"
    goals_block = "\n".join(f"- {g['horizon_label']}: {g['description']}" for g in goals)

    resp = _complete(
        settings,
        model=settings.llm_model,
        messages=[
            {
                "role": "system",
                "content": (
                    "あなたはキャリアアドバイザーです。ユーザーの現在のスキル一覧と、"
                    "期間ごとのキャリア目標が与えられます。現在のスキルから見て、"
                    "各目標に近づくために伸ばすべきスキルや取るべき行動を、"
                    "目標ごとに具体的に提案してください。\n\n"
                    "出力は次の形式のJSONオブジェクトのみ。入力された目標と同じ数・同じ順序の"
                    "要素を含めること。\n"
                    '{"by_horizon": [{"horizon": "目標の見出し", "advice": "具体的な提案(2〜4文)"}]}\n\n'
                    f"現在のスキル一覧:\n{skills_block}"
                ),
            },
            {"role": "user", "content": goals_block},
        ],
    )
    data = _parse_json_object(resp.choices[0].message.content or "{}")
    return {"by_horizon": data.get("by_horizon", [])}
