"""Small guards for provider fallback isolation and embedding batches."""
from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock,patch

import pytest


@pytest.mark.asyncio
async def test_embedding_batches_preserve_order_across_chunks():
    from app.services.vector_store import _get_embeddings
    texts=[f'entry-{i}' for i in range(19)]
    async def fake(**kwargs):
        batch=kwargs['input']
        return SimpleNamespace(data=[{'index':i,'embedding':[float(t.split('-')[1])]} for i,t in reversed(list(enumerate(batch)))])
    with patch('litellm.aembedding',side_effect=fake) as api:
        result=await _get_embeddings(texts)
    assert result==[[float(i)] for i in range(19)]
    assert [len(c.kwargs['input']) for c in api.call_args_list]==[8,8,3]


@pytest.mark.asyncio
async def test_missing_embedding_fails_without_misaligning_entries():
    from app.services.vector_store import _get_embeddings
    with patch('litellm.aembedding',AsyncMock(return_value=SimpleNamespace(data=[{'index':1,'embedding':[1.0]}]))):
        with pytest.raises(ValueError,match='incomplete'):
            await _get_embeddings(['first','second'])


@pytest.mark.asyncio
async def test_empty_embeddings_do_not_call_provider():
    from app.services.vector_store import _get_embeddings
    with patch('litellm.aembedding',AsyncMock()) as api:
        assert await _get_embeddings([])==[]
        api.assert_not_awaited()


@pytest.mark.asyncio
async def test_provider_fallback_discards_primary_specific_settings(monkeypatch):
    from app.core.config import settings
    from app.services.cached_llm import CachedLLMService
    monkeypatch.setattr(settings,'LLM_FALLBACK_MODEL','zai/glm-4.5-flash')
    primary=SimpleNamespace(run=AsyncMock(side_effect=RuntimeError('synthetic provider outage')))
    async def validate_fallback(prompt,model_settings):
        assert 'extra_body' not in model_settings
        assert model_settings['max_tokens']==4096
        return SimpleNamespace(output={'ok':True})
    fallback=SimpleNamespace(run=AsyncMock(side_effect=validate_fallback))
    with patch('app.services.llm_config.get_llm_agent',side_effect=[primary,fallback]):
        result,_=await CachedLLMService()._call_llm_with_fallback('test','moonshot/kimi-k2.6',None,temperature=1.0,extra_body={'thinking':{'type':'enabled'}})
    assert result=={'ok':True}


@pytest.mark.asyncio
@pytest.mark.parametrize('method,data,expected',[('store_profile',{'skills':['Python','FastAPI'],'summary':'Backend engineer'},['Python','FastAPI','Backend engineer']),('store_code',{'contributions':['API','Tests']},['API','Tests'])])
async def test_storage_keeps_texts_aligned_and_waits_for_embeddings_before_session(method,data,expected):
    from app.services import vector_store as vs
    session=MagicMock();session.commit=AsyncMock()
    factory=MagicMock();factory.return_value.__aenter__=AsyncMock(return_value=session);factory.return_value.__aexit__=AsyncMock(return_value=False)
    async def vectors(texts):
        assert texts==expected
        factory.assert_not_called()
        return [[float(i)] for i in range(len(texts))]
    with patch.object(vs,'_get_embeddings',side_effect=vectors),patch.object(vs,'async_session',factory):
        await getattr(vs.VectorStore('00000000-0000-0000-0000-000000000001'),method)(data)
    rows=[c.args[0] for c in session.add.call_args_list]
    assert [r.content_text for r in rows]==expected
    assert [r.embedding for r in rows]==[[float(i)] for i in range(len(expected))]
    session.commit.assert_awaited_once()
