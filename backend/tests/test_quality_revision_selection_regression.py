import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


class QualityRevisionSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def review(self, reviews):
        from app.workflows.activities.quality_review import review_questions
        questions=[{'question_text':'Synthetic question','category':category,'difficulty':'Medium'}
                   for category in ['role_fit','technical_depth','execution_ownership','communication','risk_flags']
                   for _ in range(3)]
        with patch('app.services.cached_llm.CachedLLMService'), patch(
            'app.prompts.get_prompt_with_config', return_value=SimpleNamespace(prompt='test')
        ), patch('app.workflows.utils.run_llm_with_prompt_config_heartbeat', new=AsyncMock(
            return_value={'question_reviews':reviews}
        )), patch('temporalio.activity.heartbeat'):
            return await inspect.unwrap(review_questions)(questions)

    async def test_selects_plural_issues_verdicts_and_legacy_issues(self):
        result=await self.review([
            {'question_index':0,'issues':['Unsupported assumption'],'verdict':'revise','evidence_score':55},
            {'question_index':1,'issues':['Optional style advice'],'verdict':'pass','evidence_score':95},
            {'question_index':2,'issue':'Legacy format','evidence_score':85},
            {'question_index':3,'issues':[],'verdict':'reject','evidence_score':75},
        ])
        self.assertEqual([q['question_index'] for q in result['questions_to_revise']],[0,2,3])
        self.assertEqual(result['verdict'],'NEEDS_REVISION')
        self.assertEqual(len(result['question_reviews']),4)

    async def test_low_evidence_cannot_pass_without_revision(self):
        result=await self.review([
            {'question_index':0,'issues':[],'verdict':'pass','evidence_score':40},
        ])
        self.assertEqual(len(result['questions_to_revise']),1)
        self.assertEqual(result['verdict'],'NEEDS_REVISION')


if __name__=='__main__':
    unittest.main()
