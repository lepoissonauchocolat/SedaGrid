import subprocess
from pathlib import Path

import pytest

from app.configuration import ApplicationSettings
from app.services.turkish_g2p_service import (
    MfaSubprocessG2PBackend,
    TurkishG2PError,
    TurkishG2PService,
    parse_mfa_dictionary_text,
)


def test_mock_turkish_g2p_converts_unicode_and_persists_dictionary_cache(
    isolated_application_settings: ApplicationSettings,
) -> None:
    isolated_application_settings.mfa_g2p_use_mock = True
    first_service = TurkishG2PService(isolated_application_settings)

    first_result = first_service.convert_lyrics_to_phonemes(
        "İstanbul'da ışıklar çiğdem İstanbul'da"
    )
    assert first_result.backend_name == "mock"
    assert first_result.normalized_words == (
        "istanbul'da",
        "ışıklar",
        "çiğdem",
        "istanbul'da",
    )
    assert first_result.out_of_vocabulary_words == ()
    assert first_result.cache_hit_count == 0
    assert first_result.cache_miss_count == 3
    assert "tS i G d e m" in first_result.phoneme_sequence
    assert isolated_application_settings.get_mfa_g2p_cache_file().is_file()

    second_service = TurkishG2PService(isolated_application_settings)
    second_result = second_service.convert_lyrics_to_phonemes("IŞIKLAR ÇİĞDEM")
    assert second_result.cache_hit_count == 2
    assert second_result.cache_miss_count == 0
    assert second_result.phoneme_sequence == "1 S 1 k l a r tS i G d e m"


def test_turkish_g2p_reports_out_of_vocabulary_words_clearly(
    isolated_application_settings: ApplicationSettings,
) -> None:
    isolated_application_settings.mfa_g2p_use_mock = True
    g2p_service = TurkishG2PService(isolated_application_settings)

    result = g2p_service.convert_lyrics_to_phonemes("araba qwerty güneş")
    assert result.out_of_vocabulary_words == ("qwerty",)
    assert result.phoneme_sequence == "a r a b a g y n e S"

    with pytest.raises(TurkishG2PError, match="qwerty"):
        g2p_service.convert_lyrics_to_phonemes(
            "araba qwerty",
            raise_on_out_of_vocabulary=True,
        )


def test_parse_mfa_dictionary_text_handles_tabs_and_spaces() -> None:
    raw_dictionary = (
        "araba\ta r a b a\n"
        "ışık 1 S 1 k\n"
        "araba\ta r a b aː\n"
        "malformed_single_token\n"
    )
    parsed = parse_mfa_dictionary_text(raw_dictionary)
    assert parsed == {
        "araba": ["a", "r", "a", "b", "a"],
        "ışık": ["1", "S", "1", "k"],
    }


def test_mfa_subprocess_backend_executes_and_surfaces_stderr_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_model_path = tmp_path / "turkish_mfa.zip"
    fake_model_path.write_bytes(b"zip-placeholder")

    backend = MfaSubprocessG2PBackend(
        conda_executable="conda",
        conda_environment_name="mfa",
        turkish_g2p_model_path=fake_model_path,
    )

    recorded_commands: list[list[str]] = []

    def fake_successful_run(
        command_arguments: list[str],
        capture_output: bool,
        text: bool,
        check: bool,
        shell: bool,
        timeout: int,
    ) -> subprocess.CompletedProcess[str]:
        assert shell is False
        del capture_output, text, check, timeout
        recorded_commands.append(command_arguments)
        output_path = Path(command_arguments[-1])
        output_path.write_text("araba\ta r a b a\n", encoding="utf-8")
        return subprocess.CompletedProcess(
            args=command_arguments,
            returncode=0,
            stdout="ok",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_successful_run)
    predictions = backend.predict_phonemes_for_words(["araba"])
    assert predictions == {"araba": ["a", "r", "a", "b", "a"]}
    assert recorded_commands[0][:6] == [
        "conda",
        "run",
        "--no-capture-output",
        "-n",
        "mfa",
        "mfa",
    ]

    def fake_failing_run(
        command_arguments: list[str],
        capture_output: bool,
        text: bool,
        check: bool,
        shell: bool,
        timeout: int,
    ) -> subprocess.CompletedProcess[str]:
        assert shell is False
        del capture_output, text, check, timeout
        return subprocess.CompletedProcess(
            args=command_arguments,
            returncode=1,
            stdout="",
            stderr="CondaEnvironmentNotFoundError: Could not find environment: mfa",
        )

    monkeypatch.setattr(subprocess, "run", fake_failing_run)
    with pytest.raises(TurkishG2PError, match="Could not find environment: mfa"):
        backend.predict_phonemes_for_words(["araba"])


def test_mfa_subprocess_backend_validates_missing_model_and_environment_name(
    tmp_path: Path,
) -> None:
    missing_model_backend = MfaSubprocessG2PBackend(
        conda_executable="conda",
        conda_environment_name="mfa",
        turkish_g2p_model_path=tmp_path / "does_not_exist.zip",
    )
    with pytest.raises(TurkishG2PError, match="not found"):
        missing_model_backend.predict_phonemes_for_words(["araba"])

    existing_model = tmp_path / "turkish_mfa.zip"
    existing_model.write_bytes(b"placeholder")
    unsafe_env_backend = MfaSubprocessG2PBackend(
        conda_executable="conda",
        conda_environment_name="--malicious",
        turkish_g2p_model_path=existing_model,
    )
    with pytest.raises(TurkishG2PError, match="Invalid MFA Conda environment name"):
        unsafe_env_backend.build_command(
            input_word_list_path=tmp_path / "in.txt",
            output_dictionary_path=tmp_path / "out.txt",
        )
