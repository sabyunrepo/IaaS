"""Provider request compatibility for the Luna OCR migration."""
from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_pdf_ocr_uses_non_reasoning_luna_request(tmp_path, monkeypatch):
    from app.services import document_parser as dp

    pdf = tmp_path / 'synthetic.pdf'
    pdf.write_bytes(b'%PDF-1.4 synthetic fixture')
    monkeypatch.setattr(dp, '_pdf_to_images', AsyncMock(return_value=['c3ludGhldGlj']))
    dp._openai_vision_semaphore = None
    response = type('Response', (), {
        'raise_for_status': lambda self: None,
        'json': lambda self: {'choices': [{'message': {'content': '# Jittda Resume'}}]},
    })()
    with patch('httpx.AsyncClient') as client_type:
        post = client_type.return_value.__aenter__.return_value.post
        post.return_value = response
        text = await dp._extract_with_openai_vision(str(pdf))
        payload = post.call_args.kwargs['json']

    assert text == '# Jittda Resume'
    assert payload['model'] == 'gpt-6-luna'
    assert payload['reasoning_effort'] == 'none'
    assert payload['max_completion_tokens'] == 16000
    assert 'max_tokens' not in payload
    assert payload['messages'][0]['content'][1]['type'] == 'image_url'
