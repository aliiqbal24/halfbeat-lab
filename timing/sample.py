"""Deliberately unsafe policy. Dispatch every decoded booking, even later corrections."""

from functools import lru_cache

from agent import Agent, LocalASR


@lru_cache(maxsize=1)
def engine():
    return LocalASR()


def open_call(tool):
    def listen(kind, **event):
        if kind == "decoded":
            tool(event["action"])

    return Agent(engine(), listen)
