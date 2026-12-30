from enum import StrEnum

class FridayReplyChunkType(StrEnum):
    TEXT      = "text"
    THINKING  = "thinking"
    TOOL_CALL = "tool_call"
    ERROR     = "error"

type FridayReplyChunk = tuple[FridayReplyChunkType, str]
