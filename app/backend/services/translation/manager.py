"""One persisted job lifecycle; legacy LLM checks and checkpoints remain shared."""
from ... import translation
from .engines.base import CAPABILITIES


def create(pid,pages=None,engine='llm',provider=None,paragraph_ids=None,external_consent=False):
    return translation.create_job(pid,pages,engine,provider,paragraph_ids,external_consent)


def get(jid):return translation.job_row(jid)


def control(jid,action):return translation.control(jid,action)
