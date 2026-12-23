import inspect,json
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import pytest

@pytest.mark.asyncio
async def test_review_receives_indexed_questions_and_document_code_evidence():
    from app.workflows.activities.quality_review import review_questions
    questions=[{'id':'q1','question_text':'How was the Python service tested?','category':'technical_depth','difficulty':'Medium','context_bridge':'Resume project','skills_assessed':['Python']}]
    analysis={'document_analysis':{'profile':{'skills':['Python'],'projects':[{'name':'Synthetic API','description':'Implemented unit tests'}]},'raw_texts':['DO NOT SEND RAW OCR AGAIN']},'code_analysis':{'repositories':[{'repo_name':'synthetic-api','analysis':{'tech_stack':['Python']},'notable_implementations':[{'title':'Unit tests','file_path':'tests/test_api.py','code_snippet':'assert response.status_code == 200'}]}]}}
    captured={}
    def prompt(file,name,**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(name=name)
    with patch('app.services.cached_llm.CachedLLMService'),patch('app.prompts.get_prompt_with_config',side_effect=prompt),patch('app.workflows.utils.run_llm_with_prompt_config_heartbeat',new=AsyncMock(return_value={})),patch('temporalio.activity.heartbeat'):
        await inspect.unwrap(review_questions)(questions,'en',analysis)
    payload=json.loads(captured['questions'])
    assert payload['questions'][0]['question_index']==0
    assert payload['questions'][0]['context_bridge']=='Resume project'
    assert payload['source_evidence']['profile']['skills']==['Python']
    assert payload['source_evidence']['repositories'][0]['notable_implementations'][0]['file_path']=='tests/test_api.py'
    assert 'DO NOT SEND RAW OCR AGAIN' not in captured['questions']
