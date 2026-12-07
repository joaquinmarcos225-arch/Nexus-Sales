import base64
from types import SimpleNamespace

from app.services import audio_transcription as at


def test_decode_audio_base64_plain_and_data_url():
    raw = b"OggS\x00fake-opus"
    enc = base64.b64encode(raw).decode()
    assert at.decode_audio_base64(enc) == raw
    assert at.decode_audio_base64(f"data:audio/ogg;base64,{enc}") == raw
    assert at.decode_audio_base64("") is None
    assert at.decode_audio_base64(None) is None


def test_decode_audio_base64_rejects_oversize(monkeypatch):
    monkeypatch.setattr(at, "MAX_AUDIO_BYTES", 4)
    assert at.decode_audio_base64(base64.b64encode(b"123456").decode()) is None


def test_transcribed_message():
    assert at.transcribed_message("Sí, me interesa el martes") == "🎤 Audio: Sí, me interesa el martes"
    assert at.transcribed_message("") == at.VOICE_NOTE_PLACEHOLDER
    assert at.transcribed_message(None) == at.VOICE_NOTE_PLACEHOLDER


def test_extension_from_mime():
    assert at._extension("audio/ogg; codecs=opus") == "ogg"
    assert at._extension("audio/mpeg") == "mp3"
    assert at._extension(None) == "ogg"


def test_transcribe_audio_uses_openai(monkeypatch):
    calls = {}

    class _Transcriptions:
        def create(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(text="  Dale, el jueves a las 10  ")

    fake_client = SimpleNamespace(audio=SimpleNamespace(transcriptions=_Transcriptions()))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr("app.services.openai_service._client", lambda: fake_client)

    out = at.transcribe_audio(b"OggS-data", "audio/ogg; codecs=opus")
    assert out == "Dale, el jueves a las 10"
    assert calls["file"][0] == "audio.ogg"
    assert calls["file"][2] == "audio/ogg"


def test_transcribe_audio_failure_returns_none(monkeypatch):
    def _boom():
        raise RuntimeError("down")

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr("app.services.openai_service._client", _boom)
    assert at.transcribe_audio(b"OggS-data", "audio/ogg") is None


def test_transcribe_audio_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert at.transcribe_audio(b"OggS-data", "audio/ogg") is None


def test_resolve_inbound_body_with_audio_transcribes(monkeypatch):
    monkeypatch.setattr(at, "decode_audio_base64", lambda _v: b"OggS")
    monkeypatch.setattr(at, "transcribe_audio", lambda _d, _m=None: "Mañana a las 15")
    out = at.resolve_inbound_body_with_audio(
        body="[Mandó una nota de voz]",
        audio_base64="xxxx",
        audio_mime="audio/ogg",
    )
    assert out == "🎤 Audio: Mañana a las 15"


def test_resolve_inbound_body_without_audio_keeps_text():
    assert at.resolve_inbound_body_with_audio(body="Hola", audio_base64=None) == "Hola"
