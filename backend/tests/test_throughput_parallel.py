import asyncio
import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class ReportParallelTests(unittest.IsolatedAsyncioTestCase):
    def pair(self, values):
        started=set()
        ready=asyncio.Event()
        async def operation(name):
            started.add(name)
            if len(started)==2:
                ready.set()
            await asyncio.wait_for(ready.wait(),0.3)
            return values[name]
        return operation

    async def test_finalization_runs_summary_and_guide_together(self):
        from app.workflows.activities.finalization import finalize_output
        operation=self.pair({'candidate_summary':{'summary_text':'Synthetic summary'},'interviewer_guide':{'guide_text':'Synthetic guide'}})
        async def run(llm, config, **kwargs):
            return await operation(config.name)
        with patch('app.services.cached_llm.CachedLLMService'),patch('app.prompts.get_prompt_with_config',side_effect=lambda file,name,**kwargs:SimpleNamespace(name=name)),patch('app.workflows.utils.run_llm_with_prompt_config_heartbeat',side_effect=run),patch('temporalio.activity.heartbeat'),patch('app.services.storage_service.get_storage') as storage:
            storage.return_value.upload_json.return_value='synthetic-output.json'
            result=await inspect.unwrap(finalize_output)([{'id':'q1','question_text':'Synthetic question','category':'role_fit'}],{}, {'raw_input':{}})
        self.assertEqual(result['candidate_summary']['summary_text'],'Synthetic summary')
        self.assertEqual(result['interviewer_guide']['guide_text'],'Synthetic guide')

    async def test_deep_analysis_runs_radar_and_skill_matching_together(self):
        from app.workflows.activities.analysis_generation import generate_deep_analysis
        operation=self.pair({'radar':None,'skills':None})
        with patch('app.workflows.activities.analysis_generation._llm_calculate_radar_scores',new=lambda *args,**kwargs:operation('radar')),patch('app.workflows.activities.analysis_generation._llm_build_skill_table',new=lambda *args,**kwargs:operation('skills')),patch('temporalio.activity.heartbeat'):
            result=await inspect.unwrap(generate_deep_analysis)({'requirements':[]},None,{'profile':{}})
        self.assertEqual(len(result['radar_candidate']),5)
        self.assertEqual(result['skill_table'],[])

    async def test_decision_runs_summary_and_tips_together(self):
        from app.workflows.activities.decision_generation import generate_decision_support
        from app.models.decision import DecisionSummary,InterviewerGuideTips
        operation=self.pair({'summary':DecisionSummary(concerns=['Synthetic concern']),'tips':InterviewerGuideTips()})
        with patch('app.workflows.activities.decision_generation._llm_generate_decision_summary',new=lambda *args,**kwargs:operation('summary')),patch('app.workflows.activities.decision_generation._llm_generate_interviewer_tips',new=lambda *args,**kwargs:operation('tips')),patch('temporalio.activity.heartbeat'):
            result=await inspect.unwrap(generate_decision_support)({},[],{'requirements':[]},{'profile':{}})
        self.assertEqual(result['summary']['concerns'],['Synthetic concern'])


class ConcurrentCleanupTests(unittest.IsolatedAsyncioTestCase):
    async def test_failure_cancels_and_joins_other_operations(self):
        from app.workflows.utils import gather_with_cancel
        entered=asyncio.Event();closed=asyncio.Event()
        async def fail():
            await entered.wait()
            raise ValueError('synthetic failure')
        async def other():
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                closed.set()
        with self.assertRaisesRegex(ValueError,'synthetic failure'):
            await gather_with_cancel(fail(),other())
        self.assertTrue(closed.is_set())

    async def test_provider_calls_are_cancelled_on_primary_and_fallback(self):
        from app.services.cached_llm import CachedLLMService
        from app.core.config import settings
        for fallback in (False,True):
            with self.subTest(fallback=fallback):
                entered=asyncio.Event();closed=asyncio.Event()
                async def slow(*args,**kwargs):
                    entered.set()
                    try:
                        await asyncio.Event().wait()
                    finally:
                        closed.set()
                agent=MagicMock();agent.run=AsyncMock(side_effect=slow)
                first=MagicMock();first.run=AsyncMock(side_effect=RuntimeError('synthetic failure'))
                agents=[first,agent] if fallback else [agent]
                with patch('app.services.llm_config.get_llm_agent',side_effect=agents),patch.object(settings,'LLM_FALLBACK_MODEL','synthetic/fallback'):
                    task=asyncio.create_task(CachedLLMService()._call_llm_with_fallback('synthetic','synthetic/primary',None))
                    await asyncio.wait_for(entered.wait(),0.3)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                    self.assertTrue(closed.is_set(),'Cancelled activities must stop their provider call')
