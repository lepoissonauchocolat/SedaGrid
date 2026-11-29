import json
import logging
import re
import shlex
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.configuration import ApplicationSettings
from app.utils.turkish_text_normalizer import tokenize_turkish_lyrics

logger = logging.getLogger(__name__)

SAFE_CONDA_ENVIRONMENT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

TURKISH_MOCK_PHONEME_MAP: dict[str, str] = {
    "a": "a",
    "â": "a",
    "b": "b",
    "c": "dZ",
    "ç": "tS",
    "d": "d",
    "e": "e",
    "f": "f",
    "g": "g",
    "ğ": "G",
    "h": "h",
    "ı": "1",
    "i": "i",
    "î": "i",
    "j": "Z",
    "k": "k",
    "l": "l",
    "m": "m",
    "n": "n",
    "o": "o",
    "ö": "2",
    "p": "p",
    "r": "r",
    "s": "s",
    "ş": "S",
    "t": "t",
    "u": "u",
    "û": "u",
    "ü": "y",
    "v": "v",
    "y": "j",
    "z": "z",
}


class TurkishG2PError(RuntimeError):
    pass


@dataclass(frozen=True)
class G2PWordPronunciation:
    word: str
    phonemes: tuple[str, ...]
    from_cache: bool
    is_out_of_vocabulary: bool


@dataclass(frozen=True)
class G2PConversionResult:
    normalized_words: tuple[str, ...]
    word_pronunciations: tuple[G2PWordPronunciation, ...]
    phoneme_sequence: str
    out_of_vocabulary_words: tuple[str, ...]
    backend_name: str
    cache_hit_count: int
    cache_miss_count: int


class TurkishG2PBackend(Protocol):
    @property
    def backend_name(self) -> str: ...

    def predict_phonemes_for_words(
        self,
        normalized_words: list[str],
    ) -> dict[str, list[str]]: ...


def parse_mfa_dictionary_text(dictionary_text: str) -> dict[str, list[str]]:
    pronunciations: dict[str, list[str]] = {}
    for raw_line in dictionary_text.splitlines():
        cleaned_line = raw_line.strip()
        if not cleaned_line:
            continue
        if "\t" in cleaned_line:
            word_part, phoneme_part = cleaned_line.split("\t", maxsplit=1)
            word_token = word_part.strip()
            phoneme_tokens = [token for token in phoneme_part.strip().split() if token]
        else:
            parts = cleaned_line.split()
            if len(parts) < 2:
                continue
            word_token = parts[0]
            phoneme_tokens = parts[1:]
        if word_token and phoneme_tokens and word_token not in pronunciations:
            pronunciations[word_token] = phoneme_tokens
    return pronunciations


class MockTurkishG2PBackend:
    @property
    def backend_name(self) -> str:
        return "mock"

    def predict_phonemes_for_words(
        self,
        normalized_words: list[str],
    ) -> dict[str, list[str]]:
        predictions: dict[str, list[str]] = {}
        for word in normalized_words:
            phonemes: list[str] = []
            contains_unknown_character = False
            for character in word:
                if character in {"'", "-"}:
                    continue
                mapped_phoneme = TURKISH_MOCK_PHONEME_MAP.get(character)
                if mapped_phoneme is None:
                    contains_unknown_character = True
                    break
                phonemes.append(mapped_phoneme)
            if not contains_unknown_character and phonemes:
                predictions[word] = phonemes
        return predictions


class MfaSubprocessG2PBackend:
    def __init__(
        self,
        conda_executable: str,
        conda_environment_name: str,
        turkish_g2p_model_path: Path,
        timeout_seconds: int = 120,
    ) -> None:
        self.conda_executable = conda_executable.strip()
        self.conda_environment_name = conda_environment_name.strip()
        self.turkish_g2p_model_path = turkish_g2p_model_path
        self.timeout_seconds = timeout_seconds

    @property
    def backend_name(self) -> str:
        return "mfa"

    def build_command(
        self,
        input_word_list_path: Path,
        output_dictionary_path: Path,
    ) -> list[str]:
        if not self.conda_executable:
            raise TurkishG2PError("MFA executable path is not configured.")
        if Path(self.conda_executable).name == "mfa":
            return [
                self.conda_executable,
                "g2p",
                str(input_word_list_path),
                str(self.turkish_g2p_model_path),
                str(output_dictionary_path),
            ]
        if not SAFE_CONDA_ENVIRONMENT_PATTERN.fullmatch(self.conda_environment_name):
            raise TurkishG2PError(
                f"Invalid MFA Conda environment name: {self.conda_environment_name!r}."
            )
        return [
            self.conda_executable,
            "run",
            "--no-capture-output",
            "-n",
            self.conda_environment_name,
            "mfa",
            "g2p",
            str(input_word_list_path),
            str(self.turkish_g2p_model_path),
            str(output_dictionary_path),
        ]

    def predict_phonemes_for_words(
        self,
        normalized_words: list[str],
    ) -> dict[str, list[str]]:
        if not normalized_words:
            return {}
        if not self.turkish_g2p_model_path.is_file():
            raise TurkishG2PError(
                f"MFA Turkish G2P model file was not found at "
                f"{self.turkish_g2p_model_path}. Configure MFA_TURKISH_G2P_MODEL_PATH "
                f"or set MFA_G2P_USE_MOCK=true for offline development."
            )

        with tempfile.TemporaryDirectory(prefix="sedagrid_mfa_g2p_") as temporary_directory:
            temporary_root = Path(temporary_directory)
            input_word_list_path = temporary_root / "input_words.txt"
            output_dictionary_path = temporary_root / "output_dictionary.txt"
            input_word_list_path.write_text(
                "\n".join(normalized_words) + "\n",
                encoding="utf-8",
            )

            command_arguments = self.build_command(
                input_word_list_path=input_word_list_path,
                output_dictionary_path=output_dictionary_path,
            )
            formatted_command = shlex.join(command_arguments)
            logger.info("Executing MFA Turkish G2P command: %s", formatted_command)

            try:
                completed_process = subprocess.run(
                    command_arguments,
                    capture_output=True,
                    text=True,
                    check=False,
                    shell=False,
                    timeout=self.timeout_seconds,
                )
            except FileNotFoundError as error:
                raise TurkishG2PError(
                    f"MFA executable not found while running `{formatted_command}`: {error}. "
                    f"Verify MFA_CONDA_EXECUTABLE or set MFA_G2P_USE_MOCK=true."
                ) from error
            except subprocess.TimeoutExpired as error:
                raise TurkishG2PError(
                    f"MFA G2P command timed out after {self.timeout_seconds}s: "
                    f"`{formatted_command}`."
                ) from error

            if completed_process.returncode != 0:
                captured_stderr = completed_process.stderr.strip() or "(empty stderr)"
                logger.error(
                    "MFA Turkish G2P command failed (exit %s): %s | stderr: %s",
                    completed_process.returncode,
                    formatted_command,
                    captured_stderr,
                )
                raise TurkishG2PError(
                    f"MFA G2P command exited with status {completed_process.returncode}: "
                    f"`{formatted_command}`. stderr: {captured_stderr}"
                )

            if not output_dictionary_path.is_file():
                raise TurkishG2PError(
                    f"MFA G2P command succeeded (`{formatted_command}`) but did not produce "
                    f"the expected pronunciation dictionary output."
                )

            dictionary_content = output_dictionary_path.read_text(encoding="utf-8")
            return parse_mfa_dictionary_text(dictionary_content)


class TurkishG2PService:
    def __init__(
        self,
        application_settings: ApplicationSettings,
        g2p_backend: TurkishG2PBackend | None = None,
    ) -> None:
        self.application_settings = application_settings
        self.g2p_backend: TurkishG2PBackend = (
            g2p_backend or self.build_configured_backend()
        )
        self.cache_file_path = application_settings.get_mfa_g2p_cache_file()
        self.lexicon_cache: dict[str, dict[str, list[str]]] = self.load_disk_cache()

    def build_configured_backend(self) -> TurkishG2PBackend:
        if self.application_settings.mfa_g2p_use_mock:
            return MockTurkishG2PBackend()
        return MfaSubprocessG2PBackend(
            conda_executable=self.application_settings.mfa_conda_executable,
            conda_environment_name=self.application_settings.mfa_conda_environment_name,
            turkish_g2p_model_path=self.application_settings.get_mfa_turkish_g2p_model_file(),
        )

    def load_disk_cache(self) -> dict[str, dict[str, list[str]]]:
        if not self.cache_file_path.is_file():
            return {}
        try:
            raw_data = json.loads(self.cache_file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw_data, dict):
            return {}
        validated_cache: dict[str, dict[str, list[str]]] = {}
        for backend_key, backend_entries in raw_data.items():
            if not isinstance(backend_key, str) or not isinstance(backend_entries, dict):
                continue
            normalized_entries: dict[str, list[str]] = {}
            for word_key, phoneme_list in backend_entries.items():
                if (
                    isinstance(word_key, str)
                    and isinstance(phoneme_list, list)
                    and all(isinstance(item, str) for item in phoneme_list)
                ):
                    normalized_entries[word_key] = list(phoneme_list)
            validated_cache[backend_key] = normalized_entries
        return validated_cache

    def persist_disk_cache(self) -> None:
        self.cache_file_path.parent.mkdir(parents=True, exist_ok=True)
        serialized_cache = json.dumps(
            self.lexicon_cache,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        self.cache_file_path.write_text(serialized_cache + "\n", encoding="utf-8")

    def convert_lyrics_to_phonemes(
        self,
        raw_lyrics: str,
        raise_on_out_of_vocabulary: bool = False,
    ) -> G2PConversionResult:
        normalized_words = tokenize_turkish_lyrics(raw_lyrics)
        backend_name = self.g2p_backend.backend_name
        if not normalized_words:
            return G2PConversionResult(
                normalized_words=(),
                word_pronunciations=(),
                phoneme_sequence="",
                out_of_vocabulary_words=(),
                backend_name=backend_name,
                cache_hit_count=0,
                cache_miss_count=0,
            )

        backend_cache = self.lexicon_cache.setdefault(backend_name, {})
        unique_ordered_words = list(dict.fromkeys(normalized_words))
        uncached_words = [word for word in unique_ordered_words if word not in backend_cache]
        cached_words_set = set(unique_ordered_words) - set(uncached_words)

        newly_predicted: dict[str, list[str]] = {}
        if uncached_words:
            newly_predicted = self.g2p_backend.predict_phonemes_for_words(uncached_words)
            if newly_predicted:
                backend_cache.update(newly_predicted)
                self.persist_disk_cache()

        word_pronunciations: list[G2PWordPronunciation] = []
        collected_phonemes: list[str] = []
        out_of_vocabulary_words: list[str] = []

        for word in normalized_words:
            phonemes = backend_cache.get(word)
            if phonemes:
                word_pronunciations.append(
                    G2PWordPronunciation(
                        word=word,
                        phonemes=tuple(phonemes),
                        from_cache=word in cached_words_set,
                        is_out_of_vocabulary=False,
                    )
                )
                collected_phonemes.extend(phonemes)
            else:
                word_pronunciations.append(
                    G2PWordPronunciation(
                        word=word,
                        phonemes=(),
                        from_cache=False,
                        is_out_of_vocabulary=True,
                    )
                )
                if word not in out_of_vocabulary_words:
                    out_of_vocabulary_words.append(word)

        if raise_on_out_of_vocabulary and out_of_vocabulary_words:
            joined_oov = ", ".join(out_of_vocabulary_words)
            raise TurkishG2PError(
                f"Turkish G2P could not generate pronunciations for out-of-vocabulary "
                f"words: {joined_oov}."
            )

        return G2PConversionResult(
            normalized_words=tuple(normalized_words),
            word_pronunciations=tuple(word_pronunciations),
            phoneme_sequence=" ".join(collected_phonemes),
            out_of_vocabulary_words=tuple(out_of_vocabulary_words),
            backend_name=backend_name,
            cache_hit_count=len(cached_words_set),
            cache_miss_count=len(uncached_words),
        )
