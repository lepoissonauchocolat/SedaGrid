import subprocess
from pathlib import Path

import numpy
import pytest
import soundfile

from app.configuration import ApplicationSettings
from app.services.forced_alignment_service import (
    MINIMUM_INTERVAL_DURATION_SECONDS,
    ForcedAlignmentError,
    ForcedAlignmentService,
    RawTimeInterval,
    SofaSubprocessAlignmentBackend,
    enforce_contiguous_intervals,
    parse_htk_label_file,
    parse_textgrid_tiers,
)


def write_padded_vocal_wav(
    output_path: Path,
    sample_rate_hertz: int = 44100,
    leading_silence_seconds: float = 0.25,
    voiced_seconds: float = 2.0,
    trailing_silence_seconds: float = 0.25,
) -> float:
    leading = numpy.zeros(int(round(leading_silence_seconds * sample_rate_hertz)))
    voiced_frames = int(round(voiced_seconds * sample_rate_hertz))
    time_axis = numpy.linspace(0.0, voiced_seconds, voiced_frames, endpoint=False)
    voiced = 0.35 * numpy.sin(2.0 * numpy.pi * 260.0 * time_axis)
    trailing = numpy.zeros(int(round(trailing_silence_seconds * sample_rate_hertz)))
    combined = numpy.concatenate([leading, voiced, trailing]).astype(numpy.float64)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(
        file=str(output_path),
        data=combined,
        samplerate=sample_rate_hertz,
        subtype="PCM_16",
        format="WAV",
    )
    return float(combined.shape[0]) / float(sample_rate_hertz)


def test_enforce_contiguous_intervals_fills_gaps_and_clamps_minimum_duration() -> None:
    raw_intervals = [
        RawTimeInterval(label="a", start_seconds=0.10, end_seconds=0.30),
        RawTimeInterval(label="r", start_seconds=0.30, end_seconds=0.301),
        RawTimeInterval(label="b", start_seconds=0.50, end_seconds=0.80),
    ]
    contiguous = enforce_contiguous_intervals(
        raw_intervals=raw_intervals,
        segment_duration_seconds=1.0,
    )

    assert [interval.label for interval in contiguous] == ["SP", "a", "r", "SP", "b", "SP"]
    assert contiguous[0].start_seconds == pytest.approx(0.0, abs=1e-9)
    assert contiguous[-1].end_seconds == pytest.approx(1.0, abs=1e-9)
    for index in range(len(contiguous)):
        duration = contiguous[index].end_seconds - contiguous[index].start_seconds
        assert duration >= MINIMUM_INTERVAL_DURATION_SECONDS - 1e-9
        if index < len(contiguous) - 1:
            assert contiguous[index].end_seconds == pytest.approx(
                contiguous[index + 1].start_seconds,
                abs=1e-9,
            )


def test_enforce_contiguous_intervals_rejects_overpacked_segment() -> None:
    many_intervals = [
        RawTimeInterval(label="a", start_seconds=0.0, end_seconds=0.002)
        for _ in range(10)
    ]
    with pytest.raises(ForcedAlignmentError, match="Cannot fit"):
        enforce_contiguous_intervals(
            raw_intervals=many_intervals,
            segment_duration_seconds=0.03,
        )


def test_parse_long_and_short_textgrid_and_htk_labels() -> None:
    long_textgrid = (
        'File type = "ooTextFile"\n'
        'Object class = "TextGrid"\n'
        "xmin = 0\n"
        "xmax = 1.0\n"
        "tiers? <exists>\n"
        "size = 2\n"
        "item []:\n"
        "    item [1]:\n"
        '        class = "IntervalTier"\n'
        '        name = "words"\n'
        "        xmin = 0\n"
        "        xmax = 1.0\n"
        "        intervals: size = 3\n"
        "        intervals [1]:\n"
        "            xmin = 0.0\n"
        "            xmax = 0.2\n"
        '            text = ""\n'
        "        intervals [2]:\n"
        "            xmin = 0.2\n"
        "            xmax = 0.8\n"
        '            text = "araba"\n'
        "        intervals [3]:\n"
        "            xmin = 0.8\n"
        "            xmax = 1.0\n"
        '            text = "AP"\n'
        "    item [2]:\n"
        '        class = "IntervalTier"\n'
        '        name = "phones"\n'
        "        xmin = 0\n"
        "        xmax = 1.0\n"
        "        intervals: size = 4\n"
        "        intervals [1]:\n"
        "            xmin = 0.0\n"
        "            xmax = 0.2\n"
        '            text = "SP"\n'
        "        intervals [2]:\n"
        "            xmin = 0.2\n"
        "            xmax = 0.5\n"
        '            text = "a"\n'
        "        intervals [3]:\n"
        "            xmin = 0.5\n"
        "            xmax = 0.8\n"
        '            text = "r"\n'
        "        intervals [4]:\n"
        "            xmin = 0.8\n"
        "            xmax = 1.0\n"
        '            text = "AP"\n'
    )
    words_long, phones_long = parse_textgrid_tiers(long_textgrid)
    assert [interval.label for interval in words_long] == ["SP", "araba", "AP"]
    assert [interval.label for interval in phones_long] == ["SP", "a", "r", "AP"]

    short_textgrid = (
        'File type = "ooTextFile"\n'
        'Object class = "TextGrid"\n'
        "0\n1.0\n<exists>\n1\n"
        '"IntervalTier"\n"phones"\n0\n1.0\n2\n'
        '0.0\n0.4\n"SP"\n'
        '0.4\n1.0\n"a"\n'
    )
    words_short, phones_short = parse_textgrid_tiers(short_textgrid)
    assert words_short == []
    assert [interval.label for interval in phones_short] == ["SP", "a"]

    htk_100ns = "0 1200000 SP\n1200000 5000000 a\n5000000 10000000 SP\n"
    parsed_htk = parse_htk_label_file(htk_100ns)
    assert len(parsed_htk) == 3
    assert parsed_htk[0].end_seconds == pytest.approx(0.12, abs=1e-6)
    assert parsed_htk[1].label == "a"
    assert parsed_htk[2].end_seconds == pytest.approx(1.0, abs=1e-6)


def test_mock_sofa_alignment_enforces_full_timeline_invariants(
    isolated_application_settings: ApplicationSettings,
) -> None:
    segment_wav_path = (
        isolated_application_settings.get_segments_directory() / "song01_0001.wav"
    )
    exact_duration = write_padded_vocal_wav(segment_wav_path)
    relative_path = segment_wav_path.relative_to(
        isolated_application_settings.get_storage_root_directory()
    ).as_posix()

    alignment_service = ForcedAlignmentService(isolated_application_settings)
    result = alignment_service.align_audio_segment(
        segment_name="song01_0001",
        segment_audio_relative_path=relative_path,
        lyric_text="İstanbul akşamı",
        g2p_phoneme_sequence="i s t a n b u l a k S a m 1",
    )

    assert result.backend_name == "mock"
    assert result.phoneme_intervals[0].start_seconds == pytest.approx(0.0, abs=1e-9)
    assert result.phoneme_intervals[-1].end_seconds == pytest.approx(exact_duration, abs=1e-9)
    assert result.phoneme_intervals[0].phoneme_label == "SP"
    assert result.phoneme_intervals[-1].phoneme_label == "SP"

    total_phoneme_duration = sum(
        interval.phoneme_duration_seconds for interval in result.phoneme_intervals
    )
    assert total_phoneme_duration == pytest.approx(exact_duration, abs=1e-6)
    for index, phoneme in enumerate(result.phoneme_intervals):
        assert phoneme.phoneme_duration_seconds >= MINIMUM_INTERVAL_DURATION_SECONDS - 1e-9
        if index < len(result.phoneme_intervals) - 1:
            assert phoneme.end_seconds == pytest.approx(
                result.phoneme_intervals[index + 1].start_seconds,
                abs=1e-9,
            )

    assert result.word_intervals[0].start_seconds == pytest.approx(0.0, abs=1e-9)
    assert result.word_intervals[-1].end_seconds == pytest.approx(exact_duration, abs=1e-9)


def test_sofa_subprocess_backend_supports_checkpoint_hot_swap_and_captures_stderr(
    isolated_application_settings: ApplicationSettings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sofa_repo_dir = tmp_path / "SOFA"
    sofa_repo_dir.mkdir(parents=True)
    (sofa_repo_dir / "infer.py").write_text("print('sofa')\n", encoding="utf-8")

    custom_checkpoint = tmp_path / "turkish_custom_v2.ckpt"
    custom_checkpoint.write_bytes(b"checkpoint-bytes")
    dictionary_file = tmp_path / "dictionary.txt"
    dictionary_file.write_text("SP\tSP\n", encoding="utf-8")

    segment_wav_path = (
        isolated_application_settings.get_segments_directory() / "turkish_0001.wav"
    )
    exact_duration = write_padded_vocal_wav(
        segment_wav_path,
        leading_silence_seconds=0.1,
        voiced_seconds=0.8,
        trailing_silence_seconds=0.1,
    )
    relative_path = segment_wav_path.relative_to(
        isolated_application_settings.get_storage_root_directory()
    ).as_posix()

    isolated_application_settings.sofa_use_mock = False
    isolated_application_settings.sofa_repo_path = str(sofa_repo_dir)
    isolated_application_settings.sofa_checkpoint_path = str(custom_checkpoint)
    isolated_application_settings.sofa_dictionary_path = str(dictionary_file)
    isolated_application_settings.sofa_device = "cpu"
    isolated_application_settings.sofa_output_format = "htk"

    captured_invocations: list[tuple[list[str], dict[str, str]]] = []

    def fake_sofa_run(
        command_arguments: list[str],
        cwd: str,
        env: dict[str, str],
        capture_output: bool,
        text: bool,
        check: bool,
        shell: bool,
        timeout: int,
    ) -> subprocess.CompletedProcess[str]:
        assert shell is False
        assert cwd == str(sofa_repo_dir)
        assert env["CUDA_VISIBLE_DEVICES"] == ""
        assert env["PYTORCH_CUDA_ALLOC_CONF"] == "expandable_segments:True"
        del capture_output, text, check, timeout
        captured_invocations.append((command_arguments, env))

        folder_flag_index = command_arguments.index("--folder")
        staging_folder = Path(command_arguments[folder_flag_index + 1])
        dictionary_flag_index = command_arguments.index("--dictionary")
        runtime_dict_text = Path(command_arguments[dictionary_flag_index + 1]).read_text(
            encoding="utf-8"
        )
        assert "araba\ta r a b a" in runtime_dict_text

        htk_output_dir = staging_folder / "htk" / "phones"
        htk_output_dir.mkdir(parents=True, exist_ok=True)
        (htk_output_dir / "turkish_0001.lab").write_text(
            "0 1000000 SP\n"
            "1000000 2600000 a\n"
            "2600000 4200000 r\n"
            "4200000 5800000 a\n"
            "5800000 7400000 b\n"
            "7400000 9000000 a\n"
            "9000000 10000000 SP\n",
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(
            args=command_arguments,
            returncode=0,
            stdout="aligned",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_sofa_run)
    alignment_service = ForcedAlignmentService(isolated_application_settings)
    result = alignment_service.align_audio_segment(
        segment_name="turkish_0001",
        segment_audio_relative_path=relative_path,
        lyric_text="Araba",
        g2p_phoneme_sequence="a r a b a",
    )

    assert result.backend_name == "sofa"
    assert result.checkpoint_name == "turkish_custom_v2.ckpt"
    assert result.device_used == "cpu"
    assert [phoneme.phoneme_label for phoneme in result.phoneme_intervals] == [
        "SP",
        "a",
        "r",
        "a",
        "b",
        "a",
        "SP",
    ]
    assert [word.word_text for word in result.word_intervals] == ["SP", "araba", "SP"]
    assert result.phoneme_intervals[-1].end_seconds == pytest.approx(exact_duration, abs=1e-6)
    assert "--ckpt" in captured_invocations[0][0]
    assert str(custom_checkpoint) in captured_invocations[0][0]

    def fake_failing_sofa_run(
        command_arguments: list[str],
        cwd: str,
        env: dict[str, str],
        capture_output: bool,
        text: bool,
        check: bool,
        shell: bool,
        timeout: int,
    ) -> subprocess.CompletedProcess[str]:
        del cwd, env, capture_output, text, check, shell, timeout
        return subprocess.CompletedProcess(
            args=command_arguments,
            returncode=1,
            stdout="",
            stderr="RuntimeError: checkpoint vocabulary mismatch",
        )

    monkeypatch.setattr(subprocess, "run", fake_failing_sofa_run)
    with pytest.raises(ForcedAlignmentError, match="checkpoint vocabulary mismatch"):
        alignment_service.align_audio_segment(
            segment_name="turkish_0001",
            segment_audio_relative_path=relative_path,
            lyric_text="Araba",
            g2p_phoneme_sequence="a r a b a",
        )


def test_sofa_backend_rejects_invalid_output_format_and_language_config(
    tmp_path: Path,
) -> None:
    backend_bad_format = SofaSubprocessAlignmentBackend(
        python_executable="python3",
        sofa_repo_directory=tmp_path,
        sofa_checkpoint_file=tmp_path / "model.ckpt",
        sofa_dictionary_file=tmp_path / "dict.txt",
        sofa_language_config="tr",
        sofa_output_format="invalid_format",
        sofa_device="cpu",
    )
    with pytest.raises(ForcedAlignmentError, match="Unsupported SOFA output format"):
        backend_bad_format.validate_runtime_configuration()

    backend_bad_language = SofaSubprocessAlignmentBackend(
        python_executable="python3",
        sofa_repo_directory=tmp_path,
        sofa_checkpoint_file=tmp_path / "model.ckpt",
        sofa_dictionary_file=tmp_path / "dict.txt",
        sofa_language_config="--inject",
        sofa_output_format="TextGrid",
        sofa_device="cpu",
    )
    with pytest.raises(ForcedAlignmentError, match="Invalid SOFA language config"):
        backend_bad_language.validate_runtime_configuration()
