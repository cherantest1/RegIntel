"""
LLM summarizer: turns a raw detected change (status change or news mention)
into a short, human-readable "why this matters" note plus a relevance
rating, so the dashboard doesn't just show raw scraped text.

NOTE ON FILENAME: this module is still named `claude_summarizer.py` for
historical reasons (the demo originally used the Claude API here). It now
calls the Google Gemini API's free tier instead, since Gemini's Flash models
are usable at no cost — no billing setup required, unlike most LLM APIs.
Feel free to rename this file to `summarizer.py` in your editor; just update
the one `from backend.claude_summarizer import summarize_change` line in
backend/change_detector.py to match if you do.

Uses the `google-genai` SDK. Requires GEMINI_API_KEY in the environment
(see .env.example — get a free key at https://aistudio.google.com/apikey).
If the key is missing or the API call fails, this degrades to a simple
templated summary so the demo still runs end-to-end without a key at all.
"""
import json

from backend.config import GEMINI_API_KEY, GEMINI_MODEL

_SYSTEM_PROMPT = """You are a regulatory intelligence assistant for medical device compliance teams.
You will be given a detected change involving a standard or regulation relevant to CE marking
(EU MDR 2017/745) for a specific medical device product. Respond with a compact JSON object only:
{"summary": "<one or two sentence plain-English explanation of why this matters for the product's CE marking / compliance status>",
 "relevance": "<High|Medium|Low>"}
Rules for relevance:
- High: the standard's status changed (revised/withdrawn/updated) or a news item explicitly
  confirms a standard revision, withdrawal, or new cybersecurity requirement.
- Medium: a news item mentions the standard/topic but the impact on this exact product is unclear.
- Low: tangential mention, minor/administrative update, or low confidence match.
Do not include any text outside the JSON object."""


def _fallback_summary(context: dict) -> dict:
    """Used if no API key is set or the API call fails — keeps the demo runnable for free."""
    std = context.get("standard_id", "this standard")
    product = context.get("product_name", "this product")
    alert_type = context.get("alert_type", "news_mention")
    if alert_type == "status_change":
        summary = (
            f"{std} status changed to '{context.get('new_status', 'Unknown')}'. "
            f"Review its impact on {product}'s CE marking technical documentation."
        )
        relevance = "High"
    else:
        summary = (
            f"A news item mentions {std}, which is mapped to {product}. "
            "Manual review recommended to confirm relevance."
        )
        relevance = "Medium"
    return {"summary": summary, "relevance": relevance}


def summarize_change(context: dict) -> dict:
    """
    context keys expected:
        alert_type: 'status_change' | 'news_mention'
        product_name, standard_id
        new_status (for status_change) OR title/snippet/source (for news_mention)

    Returns {"summary": str, "relevance": "High"|"Medium"|"Low"}
    """
    if not GEMINI_API_KEY:
        return _fallback_summary(context)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=GEMINI_API_KEY)
        user_content = json.dumps(context, ensure_ascii=False)

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_PROMPT,
                response_mime_type="application/json",
            ),
        )

        parsed = json.loads(response.text)
        relevance = parsed.get("relevance", "Medium")
        if relevance not in ("High", "Medium", "Low"):
            relevance = "Medium"
        return {"summary": parsed.get("summary", ""), "relevance": relevance}

    except Exception:  # noqa: BLE001 - never let a summarization failure break the pipeline
        return _fallback_summary(context)


if __name__ == "__main__":
    demo_context = {
        "alert_type": "status_change",
        "product_name": "Infusion Pump",
        "standard_id": "IEC 60601-2-24:2012",
        "new_status": "Under Revision",
    }
    print(summarize_change(demo_context))
