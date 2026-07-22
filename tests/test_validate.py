"""Tests for the empirical validation pipeline in :mod:`agora.pipeline.validate`.

The elicitation, CSV parsing, and interpretation logic are pure Python and run
everywhere. The end-to-end ``run_validation`` and the ``agora validate`` command
exercise :func:`agora.validation.compare_distributions`, which needs SciPy and
NumPy; those tests ``pytest.importorskip`` both so the suite stays green when the
optional ``validation`` extra is absent.

The unit-of-analysis and honesty guards are the point of this module: effective
n is the DISTINCT persona count (never persona x draws), and a small-n result is
reported as "insufficient power", never as validation.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

import agora.cli as cli
from agora.config import Config
from agora.llm.base import FakeLLM, LLMError
from agora.pipeline.validate import (
    MIN_PERSONAS_FOR_MATCH,
    elicit_numeric_responses,
    interpret,
    read_numeric_csv,
    run_validation,
)
from agora.store.db import connect
from agora.store.personas import PersonaStore
from agora.store.validations import ValidationStore
from agora.types import Persona


def _profile(name: str) -> dict:
    """Build a minimal persona profile sufficient for embodiment rendering."""
    return {
        "name": name,
        "age": 37,
        "occupation": {"title": "Buyer", "description": "Evaluates products."},
        "quote": "Show me the value.",
    }


def _seed_personas(conn, count: int) -> list[Persona]:
    """Persist ``count`` active personas and return them."""
    store = PersonaStore(conn)
    personas = []
    for index in range(count):
        persona = Persona(
            id=f"per_{index}",
            name=f"Persona {index}",
            profile=_profile(f"Persona {index}"),
            status="active",
        )
        store.save(persona)
        personas.append(persona)
    return personas


def _set_llm(monkeypatch: pytest.MonkeyPatch, responses: Sequence[str]) -> None:
    """Point ``agora.cli.build_llm`` at a fresh FakeLLM with scripted responses."""
    monkeypatch.setattr(cli, "build_llm", lambda config, conn: FakeLLM(list(responses)))


# --------------------------------------------------------------------------- #
# elicit_numeric_responses
# --------------------------------------------------------------------------- #
def test_elicit_numeric_parses_clamps_and_varies_framing() -> None:
    """Elicitation parses numbers, clamps to scale, and varies the framing."""
    persona = Persona(id="per_1", name="P", profile=_profile("P"), status="active")
    fake = FakeLLM(["I'd say 4 out of 5", "9 easily", "no opinion", "2"])

    values = elicit_numeric_responses(fake, persona, "Rate the appeal", 1, 5, draws=4)

    # The unparseable "no opinion" draw is skipped; "9" clamps to the scale max.
    assert values == [4.0, 5.0, 2.0]
    # Every call embodies the persona as a respondent.
    assert [call["role"] for call in fake.calls] == ["respondent"] * 4
    # Framing varies across draws so the values sample response noise.
    prompts = [call["prompt"] for call in fake.calls]
    assert len(set(prompts)) == 4


def test_elicit_numeric_no_parseable_answer_raises() -> None:
    """A persona that never emits a number is a hard error, not a silent zero."""
    persona = Persona(id="per_1", name="P", profile=_profile("P"), status="active")
    fake = FakeLLM(["no idea", "pass", "skip"])

    with pytest.raises(LLMError):
        elicit_numeric_responses(fake, persona, "Rate", 1, 5, draws=3)


def test_elicit_numeric_rejects_bad_arguments() -> None:
    """Non-positive draws and an inverted scale are rejected up front."""
    persona = Persona(id="per_1", name="P", profile=_profile("P"), status="active")
    fake = FakeLLM(["3"])
    with pytest.raises(ValueError):
        elicit_numeric_responses(fake, persona, "Rate", 1, 5, draws=0)
    with pytest.raises(ValueError):
        elicit_numeric_responses(fake, persona, "Rate", 5, 1, draws=1)


# --------------------------------------------------------------------------- #
# read_numeric_csv
# --------------------------------------------------------------------------- #
def test_read_numeric_csv_skips_header_and_blanks(tmp_path: Path) -> None:
    """A single-column CSV parses whether or not it carries a header."""
    csv_path = tmp_path / "real.csv"
    csv_path.write_text("rating\n4\n5\n\n3.5\n", encoding="utf-8")

    assert read_numeric_csv(csv_path) == [4.0, 5.0, 3.5]


def test_read_numeric_csv_missing_file_raises(tmp_path: Path) -> None:
    """A missing CSV path is a clear error."""
    with pytest.raises(FileNotFoundError):
        read_numeric_csv(tmp_path / "nope.csv")


def test_read_numeric_csv_no_numbers_raises(tmp_path: Path) -> None:
    """A CSV with no numeric values is rejected."""
    csv_path = tmp_path / "empty.csv"
    csv_path.write_text("label\nfoo\nbar\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_numeric_csv(csv_path)


# --------------------------------------------------------------------------- #
# interpret: the statistical-honesty guard
# --------------------------------------------------------------------------- #
def test_interpret_small_n_is_insufficient_power_even_when_ks_agrees() -> None:
    """The GUARD: a small-n non-rejection is NEVER phrased as validation."""
    verdict, interpretation = interpret(
        n_simulated=4, n_real=6, same_distribution=True, ks_pvalue=0.95, effect_size=0.05
    )

    assert verdict == "insufficient_power"
    lowered = interpretation.lower()
    assert "insufficient power" in lowered
    # Honest framing ("absence of evidence, not evidence of a match") is allowed,
    # but a POSITIVE claim of validation or fidelity must never appear at small n.
    assert "validated" not in lowered
    assert "not distinguishable" not in lowered
    assert "supports fidelity" not in lowered
    assert "absence of evidence" in lowered
    # Sample size and effect size are surfaced prominently, never hidden.
    assert "n=4" in interpretation
    assert "cohen" in lowered


def test_interpret_adequate_n_and_agreement_is_match() -> None:
    """Only an adequately powered non-rejection earns a 'match' verdict."""
    verdict, interpretation = interpret(
        n_simulated=MIN_PERSONAS_FOR_MATCH,
        n_real=MIN_PERSONAS_FOR_MATCH,
        same_distribution=True,
        ks_pvalue=0.6,
        effect_size=0.1,
    )
    assert verdict == "match"
    assert "not distinguishable" in interpretation.lower()


def test_interpret_adequate_n_and_disagreement_is_mismatch() -> None:
    """An adequately powered significant difference is a mismatch."""
    verdict, interpretation = interpret(
        n_simulated=40, n_real=40, same_distribution=False, ks_pvalue=0.001, effect_size=1.3
    )
    assert verdict == "mismatch"
    assert "differ significantly" in interpretation.lower()


def test_interpret_asymmetric_n_uses_the_smaller_side() -> None:
    """Effective n is the smaller of the two samples: a large-vs-tiny stays weak."""
    verdict, _ = interpret(
        n_simulated=100, n_real=3, same_distribution=True, ks_pvalue=0.9, effect_size=0.0
    )
    assert verdict == "insufficient_power"


# --------------------------------------------------------------------------- #
# run_validation: end to end (needs scipy + numpy)
# --------------------------------------------------------------------------- #
def test_run_validation_end_to_end_and_persists(conn, tmp_path: Path) -> None:
    """run_validation elicits, compares, persists, and reports honestly."""
    pytest.importorskip("scipy")
    pytest.importorskip("numpy")

    _seed_personas(conn, 3)
    csv_path = tmp_path / "real.csv"
    csv_path.write_text("rating\n4\n5\n3\n4\n5\n", encoding="utf-8")

    # 3 personas x 2 draws = 6 elicitation responses.
    fake = FakeLLM(["4", "5", "3", "4", "5", "4"])

    validation = run_validation(
        fake, conn, "Rate the appeal", 1, 5, csv_path, draws=2, project_id="proj"
    )

    # Effective n is the DISTINCT persona count, never persona x draws (which is 6).
    assert validation.n_simulated == 3
    assert len(validation.simulated_responses) == 3
    assert validation.n_real == 5
    assert validation.project_id == "proj"
    # Persisted and reloadable.
    assert ValidationStore(conn).get(validation.id) is not None
    assert ValidationStore(conn).count() == 1
    # Small n -> honest verdict, never validation.
    assert validation.meta["verdict"] == "insufficient_power"
    assert "insufficient power" in validation.meta["interpretation"].lower()
    assert "validated" not in validation.meta["interpretation"].lower()
    # Diagnostics surfaced.
    assert "effect_size" in validation.meta
    assert validation.meta["draws_per_persona"] == 2
    stability = validation.meta["response_stability"]
    assert "mean_within_persona_std" in stability
    assert len(stability["per_persona_std"]) == 3


def test_run_validation_counts_personas_not_draws(conn, tmp_path: Path) -> None:
    """With 4 personas x 5 draws, n_simulated is 4, not 20 (no pseudo-replication)."""
    pytest.importorskip("scipy")
    pytest.importorskip("numpy")

    _seed_personas(conn, 4)
    csv_path = tmp_path / "real.csv"
    csv_path.write_text("3\n4\n5\n", encoding="utf-8")
    # 4 personas x 5 draws = 20 responses.
    fake = FakeLLM([str(3 + (i % 3)) for i in range(20)])

    validation = run_validation(fake, conn, "Rate", 1, 5, csv_path, draws=5)

    assert validation.n_simulated == 4
    assert validation.meta["verdict"] == "insufficient_power"


def test_run_validation_requires_active_personas(conn, tmp_path: Path) -> None:
    """With no active personas the run is a clear error."""
    pytest.importorskip("scipy")
    pytest.importorskip("numpy")

    csv_path = tmp_path / "real.csv"
    csv_path.write_text("4\n5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        run_validation(FakeLLM([]), conn, "Rate", 1, 5, csv_path, draws=1)


# --------------------------------------------------------------------------- #
# agora validate command
# --------------------------------------------------------------------------- #
def test_validate_cmd_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``agora validate`` runs end to end and prints an honest, power-aware verdict."""
    pytest.importorskip("scipy")
    pytest.importorskip("numpy")

    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0

    config = Config.load(project)
    conn = connect(config.db_path)
    _seed_personas(conn, 3)
    conn.close()

    csv_path = tmp_path / "real.csv"
    csv_path.write_text("rating\n4\n5\n3\n4\n", encoding="utf-8")

    # 3 personas x 1 draw = 3 responses.
    _set_llm(monkeypatch, ["4", "5", "3"])

    assert (
        cli.main(
            [
                "validate",
                "--question",
                "Rate the appeal 1-5",
                "--scale-min",
                "1",
                "--scale-max",
                "5",
                "--real-csv",
                str(csv_path),
                "--draws",
                "1",
                "-p",
                str(project),
            ]
        )
        == 0
    )

    out = capsys.readouterr().out
    assert "Verdict: INSUFFICIENT_POWER" in out
    assert "Simulated personas (n): 3" in out
    assert "Real responses (n): 4" in out
    assert "Cohen's d" in out
    assert "KS test" in out
    # The guard, at the CLI boundary: never claim validation on small n.
    assert "validated" not in out.lower()

    # Persisted for later inspection.
    conn = connect(config.db_path)
    try:
        assert ValidationStore(conn).count() == 1
    finally:
        conn.close()


def test_validate_cmd_rejects_bad_scale(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An inverted scale fails fast with exit code 1 and a clear message."""
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    csv_path = tmp_path / "real.csv"
    csv_path.write_text("4\n", encoding="utf-8")

    assert (
        cli.main(
            [
                "validate",
                "--question",
                "Rate",
                "--scale-min",
                "5",
                "--scale-max",
                "1",
                "--real-csv",
                str(csv_path),
                "-p",
                str(project),
            ]
        )
        == 1
    )
    assert "scale-min" in capsys.readouterr().err
