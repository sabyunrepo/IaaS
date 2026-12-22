"""Regression coverage for the 2026-10-20 analysis heartbeat incident."""
import asyncio
import inspect
import time
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class EventLoopRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def assert_loop_remains_responsive(self, operation):
        ticks = 0
        task = asyncio.create_task(operation)
        while not task.done():
            await asyncio.sleep(0.01)
            ticks += 1
        result = await task
        self.assertGreaterEqual(ticks, 4, 'Synchronous network I/O blocked other activities and heartbeats')
        return result

    async def test_commit_traversal_allows_other_activities_to_run(self):
        from app.services.code_analyzer import CodeAnalyzer

        def slow_traversal():
            time.sleep(0.12)
            return iter([])

        with patch('pydriller.Repository') as repository:
            repository.return_value.traverse_commits.side_effect = slow_traversal
            result = await self.assert_loop_remains_responsive(CodeAnalyzer().analyze_with_pydriller(
                'https://github.com/owner/repo', job_id='heartbeat-regression'
            ))
        self.assertEqual(result['stats']['total_commits'], 0)

    async def test_github_network_calls_allow_other_activities_to_run(self):
        from app.services.github_service import GitHubService
        for method, args in [
            ('get_repo_info', ('https://github.com/owner/repo',)),
            ('get_repo_languages', ('https://github.com/owner/repo',)),
            ('get_user_repos', ('https://github.com/owner',)),
            ('get_account_type', ('owner',)),
            ('get_repo_contributors', ('https://github.com/owner/repo',)),
            ('infer_candidate_from_contributors', ('https://github.com/owner/repo', 'Alice')),
        ]:
            with self.subTest(method=method):
                service = GitHubService()
                client = MagicMock()
                repo = MagicMock()
                repo.get_languages.return_value = {'Python': 42}
                repo.get_contributors.return_value = []
                user = MagicMock()
                user.name = 'Alice'
                user.get_repos.return_value = []

                def slow_repo(*args, **kwargs):
                    time.sleep(0.12)
                    return repo

                def slow_user(*args, **kwargs):
                    time.sleep(0.12)
                    return user

                client.get_repo.side_effect = slow_repo
                client.get_user.side_effect = slow_user
                with ExitStack() as stack:
                    stack.enter_context(patch.object(service, '_get_github', return_value=client))
                    if method == 'infer_candidate_from_contributors':
                        stack.enter_context(patch.object(service, 'get_repo_contributors', new=AsyncMock(
                            return_value=[{'username': 'alice'}]
                        )))
                    await self.assert_loop_remains_responsive(getattr(service, method)(*args))

    async def test_slow_langfuse_prompt_does_not_block_jd_activity(self):
        from app.workflows.activities.jd_analysis import analyze_jd

        def slow_prompt(*args, **kwargs):
            time.sleep(0.12)
            return SimpleNamespace(prompt='test', source='yaml')

        with patch('app.prompts.get_prompt_with_config', side_effect=slow_prompt), patch(
            'app.services.cached_llm.CachedLLMService'
        ), patch('app.workflows.utils.run_llm_with_prompt_config_heartbeat', new=AsyncMock(return_value={})), patch(
            'temporalio.activity.heartbeat'
        ):
            result = await self.assert_loop_remains_responsive(inspect.unwrap(analyze_jd)('test JD'))
        self.assertIn('requirements', result)

    async def test_document_parsing_sends_repeated_heartbeats(self):
        from app.workflows.activities.document_analysis import analyze_documents
        from app.workflows.utils import run_with_heartbeat

        async def slow_parse(path):
            await asyncio.sleep(0.08)
            return SimpleNamespace(text='resume text', parser_used='test', sections=[])

        async def fast_heartbeat(coro, **kwargs):
            return await run_with_heartbeat(coro, interval=0.01, message=kwargs.get('message', 'parse'))

        with patch('app.services.document_parser.parse_document', side_effect=slow_parse), patch(
            'app.services.cached_llm.CachedLLMService'
        ), patch('app.prompts.get_prompt_with_config', return_value=SimpleNamespace(prompt='test')), patch(
            'app.workflows.utils.run_llm_with_prompt_config_heartbeat', new=AsyncMock(return_value={})
        ), patch('app.workflows.utils.run_with_heartbeat', side_effect=fast_heartbeat), patch(
            'temporalio.activity.heartbeat'
        ) as heartbeat:
            result = await inspect.unwrap(analyze_documents)({'resume_path': '/tmp/resume.pdf'})
        parsing_beats = [c for c in heartbeat.call_args_list if 'Parsing resume_path' in str(c)]
        self.assertGreaterEqual(len(parsing_beats), 4)
        self.assertIn('resume text', result['raw_texts'][0])


class PromptFallbackRegressionTests(unittest.TestCase):
    def test_langfuse_prompt_requests_have_bounded_timeout_and_no_retries(self):
        from app.prompts import get_prompt_with_config, clear_langfuse_prompt_cache
        clear_langfuse_prompt_cache()
        client = MagicMock()
        client.get_prompt.side_effect = OSError('unavailable')
        with patch('app.core.observability.is_langfuse_enabled', return_value=True), patch(
            'app.core.observability.get_langfuse_client', return_value=client
        ), patch('app.prompts._log_prompt_usage'):
            result = get_prompt_with_config('jd_analysis.yaml', 'analyze', jd_text='test', output_language='ko')
        self.assertEqual(result.source, 'yaml')
        self.assertEqual(client.get_prompt.call_args.kwargs.get('max_retries'), 0)
        self.assertEqual(client.get_prompt.call_args.kwargs.get('fetch_timeout_seconds'), 5)


if __name__ == '__main__':
    unittest.main()
