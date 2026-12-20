from app import generator


class FakeModels:
    def __init__(self, text):
        self.text, self.kwargs = text, None

    def generate_content(self, **kwargs):
        self.kwargs = kwargs
        return type("R", (), {"text": self.text})()


def fake_client(monkeypatch, text):
    models = FakeModels(text)
    monkeypatch.setattr(generator.genai, "Client", lambda api_key: type("C", (), {"models": models})())
    return models


def test_generate_sends_images_prompt_and_profile(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    models = fake_client(monkeypatch, "  Meu post #Python \n")
    out = generator.generate_post("key", "Sou dev Python", "fiz um bot", "projeto",
                                  media_note="1 foto", images=[(b"jpg", "image/jpeg"), (b"x", "image/tiff")])
    assert out == "Meu post #Python"
    k = models.kwargs
    assert k["model"] == generator.DEFAULT_MODEL
    assert len(k["contents"]) == 2  # 1 imagem válida (tiff ignorada) + prompt
    assert "fiz um bot" in k["contents"][-1] and "1 foto" in k["contents"][-1]
    assert "Sou dev Python" in k["config"].system_instruction


def test_model_override_and_empty_answer(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-outro")
    models = fake_client(monkeypatch, None)
    try:
        generator.generate_post("key", "", "x", "livro")
        assert False, "devia falhar"
    except RuntimeError as e:
        assert "não devolveu texto" in str(e)
    assert models.kwargs["model"] == "gemini-outro"
