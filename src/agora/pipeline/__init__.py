"""Agora research pipeline: brief, segments, persona synthesis, calibration.

Each stage is a plain function taking an ``agora.llm.base.LLM`` so tests can
drive it with ``FakeLLM``. The stages compose left to right: a market brief
grounds segment discovery, segments and evidence ground persona synthesis, and
calibration gates each persona before it is used in interviews.
"""
