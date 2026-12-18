import json

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from token_utils import CATALOG, count_tokens_with_overflow

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class PromptInput(BaseModel):
    prompt: str = Field(max_length=300_000)
    model: str = Field(max_length=100)
    retrieval: str = Field(default="", max_length=300_000)
    tools: str = Field(default="", max_length=300_000)
    framing_tokens: int = Field(default=0, ge=0, le=2_000_000)
    reserve_output: int = Field(default=0, ge=0, le=2_000_000)

    @field_validator("tools")
    @classmethod
    def validate_tools(cls, value: str) -> str:
        if value.strip():
            try:
                parsed = json.loads(value)
            except (ValueError, RecursionError) as error:
                raise ValueError("Tool schemas must be valid JSON.") from error
            if not isinstance(parsed, (dict, list)):
                raise ValueError("Tool schemas must be a JSON object or array.")
        return value


@app.get("/")
def welcome():
    return {"service": "Prompt Analyzer"}


@app.get("/api/models")
def models():
    return CATALOG


@app.post("/api/tokenize")
def tokenize_prompt(data: PromptInput):
    try:
        return count_tokens_with_overflow(**data.model_dump())
    except ValueError as error:
        raise HTTPException(422, detail=str(error)) from error
