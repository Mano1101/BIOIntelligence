"""Optional literature-grounded assistant using the OpenAI Responses API.

This is the one part of BIOINTELLIGENCE that sends anything to a third party:
the question and the retrieved PubMed abstracts go to OpenAI. It is off unless
you set BIOINTELLIGENCE_OPENAI_API_KEY yourself, and the panel says so.
"""

from __future__ import annotations

import json
import os


def answer_with_pubmed(question: str, articles: list[dict], api_key: str | None = None, model: str | None = None) -> dict:
    question = question.strip()
    if not question: raise ValueError("Enter a research question.")
    key = api_key or os.environ.get("BIOINTELLIGENCE_OPENAI_API_KEY")
    if not key: raise RuntimeError("Set BIOINTELLIGENCE_OPENAI_API_KEY in the environment before using the AI assistant.")
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("Install requirements.txt to enable the optional OpenAI assistant.") from exc
    if not articles: raise ValueError("Search PubMed first so the assistant has source material to cite.")
    source_bundle = [{"pmid": x.get("pmid"), "title": x.get("title"), "journal": x.get("journal"),
                      "date": x.get("pubdate"), "abstract": x.get("abstract", ""), "url": x.get("url")} for x in articles]
    instructions = (
        "You are a cautious molecular biology research assistant. Use only the supplied PubMed records as evidence. "
        "Cite factual statements inline as [PMID:123]. Do not invent citations, results, functions, or experimental observations. "
        "If abstracts do not support a claim, say the evidence is insufficient. Distinguish correlation from causality, "
        "computational predictions from experiments, and study findings from your own inference. Summarize study limitations. "
        "Do not give medical advice or imply that computational predictions replace experimental validation."
    )
    prompt = "Research question:\n" + question + "\n\nRetrieved PubMed records (metadata and abstracts):\n" + json.dumps(source_bundle, ensure_ascii=False)
    client = OpenAI(api_key=key)
    chosen = model or os.environ.get("BIOINTELLIGENCE_OPENAI_MODEL")
    if not chosen:
        raise RuntimeError(
            "No model chosen. Set BIOINTELLIGENCE_OPENAI_MODEL to a model your "
            "OpenAI account can use, or type one in the panel. This app does not "
            "guess a model name, because a wrong one just fails at the API.")
    response = client.responses.create(model=chosen, instructions=instructions,
                                       input=prompt)
    return {"question": question, "answer": response.output_text,
            "sources": [{"pmid": x.get("pmid"), "title": x.get("title"), "url": x.get("url")} for x in articles],
            "model": chosen,
            "method": "OpenAI Responses API grounded in retrieved NCBI PubMed abstracts",
            "limitations": "Generated synthesis can still omit or misread source details. Review the linked papers and verify every important interpretation."}
