import asyncio,json
from unittest.mock import patch
import pytest

@pytest.mark.asyncio
async def test_enhancement_respects_shared_account_headroom():
    from app.workflows.activities.question_enhancement import _run_batched_enhancement
    active=0;peak=0
    async def generate(question_id):
        nonlocal active,peak
        active+=1;peak=max(peak,active)
        try:
            await asyncio.sleep(0.01)
            return {question_id:{'ok':True}}
        finally:active-=1
    def prompt(*args,**kwargs):return json.loads(kwargs['questions_json'])[0]['id']
    questions=[{'id':f'q-{i}'} for i in range(20)]
    with patch('app.prompts.get_prompt_with_config',side_effect=prompt),patch('app.services.cached_llm.CachedLLMService.run_with_prompt_config',side_effect=generate):
        result=await _run_batched_enhancement(questions,'question_enhancement.yaml','enhance_terminology','enhance_terminology')
    assert set(result)=={q['id'] for q in questions}
    assert peak<=8
