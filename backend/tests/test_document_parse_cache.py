from unittest.mock import AsyncMock,patch
import pytest
from app.services.document_parser import ParseResult,parse_document

JOB='11111111-1111-1111-1111-111111111111'
OTHER_JOB='22222222-2222-2222-2222-222222222222'

class MemoryCache:
    def __init__(self): self.values={}
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass
    async def get(self,key): return self.values.get(key)
    async def setex(self,key,ttl,value): self.values[key]=value

@pytest.mark.asyncio
async def test_same_job_reuses_complete_ocr_result(tmp_path):
    path=tmp_path/'resume.pdf';path.write_bytes(b'%PDF-synthetic')
    value=ParseResult(text='Synthetic resume',metadata={'ocr':True,'source':str(path)},sections=[{'title':'Skills'}],parser_used='openai-gpt-6-luna')
    cache=MemoryCache()
    with patch('redis.asyncio.from_url',return_value=cache),patch('app.services.document_parser._parse_pdf',new=AsyncMock(return_value=value)) as parse:
        first=await parse_document(str(path),job_id=JOB)
        second=await parse_document(str(path),job_id=JOB)
    assert parse.await_count==1
    assert first==second

@pytest.mark.asyncio
async def test_file_job_and_model_changes_invalidate_cache(tmp_path):
    path=tmp_path/'resume.pdf';path.write_bytes(b'%PDF-first')
    value=ParseResult(text='Synthetic resume',metadata={'ocr':True},parser_used='openai-test')
    with patch('redis.asyncio.from_url',return_value=MemoryCache()),patch('app.services.document_parser._parse_pdf',new=AsyncMock(return_value=value)) as parse:
        await parse_document(str(path),job_id=JOB)
        path.write_bytes(b'%PDF-second')
        await parse_document(str(path),job_id=JOB)
        await parse_document(str(path),job_id=OTHER_JOB)
        with patch('app.services.document_parser.OPENAI_VISION_MODEL','synthetic-model'):
            await parse_document(str(path),job_id=OTHER_JOB)
    assert parse.await_count==4

@pytest.mark.asyncio
async def test_redis_failure_preserves_original_parser(tmp_path):
    path=tmp_path/'resume.pdf';path.write_bytes(b'%PDF-synthetic')
    value=ParseResult(text='Synthetic resume')
    with patch('redis.asyncio.from_url',side_effect=ConnectionError('offline')),patch('app.services.document_parser._parse_pdf',new=AsyncMock(return_value=value)) as parse:
        assert await parse_document(str(path),job_id=JOB)==value
    assert parse.await_count==1

@pytest.mark.asyncio
async def test_no_job_id_and_fallback_results_are_not_shared(tmp_path):
    path=tmp_path/'resume.pdf';path.write_bytes(b'%PDF-synthetic')
    value=ParseResult(text='Fallback text',parser_used='pymupdf4llm')
    with patch('redis.asyncio.from_url',return_value=MemoryCache()),patch('app.services.document_parser._parse_pdf',new=AsyncMock(return_value=value)) as parse:
        await parse_document(str(path))
        await parse_document(str(path))
        await parse_document(str(path),job_id=JOB)
        await parse_document(str(path),job_id=JOB)
    assert parse.await_count==4
