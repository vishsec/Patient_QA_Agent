# to check the output structure using oydantic models
# TypedDict is good for code editors but its does not check if "" or invalid status during run time.
# pydantic checks it acts as 5th verifier gate. 

from typing import Literal # helps me write enums (a list if allowed choices)
from pydantic import BaseModel, field_validator, Field, model_validator
from qa.gates import DISCLAIMER

class GateResult(BaseModel):
    gate: str
    passed: bool
    reason: str = ""

# lets restrict the status with Literal 
StatusType = Literal["pending_approval", "approved", "rejected", "abstained", "failed_verification"]

class Answer(BaseModel):
    status : StatusType
    answer: str = Field(min_length=1) # " " this has length of 1, tats why check_not_blank 
    citations: list[str]
    disclaimer: str
    gates: list[GateResult]

    @field_validator("answer")
    @classmethod
    def check_not_blank(cls, value:str) -> str: # checks spaces in string 
        if not value.strip(): 
            raise ValueError("text cannot be empty")
        return value

    @model_validator(mode="after")
    def disclaimer_in_text(self):
        if DISCLAIMER not in self.answer:
            raise ValueError("answer has no disclaimer")
        return self

