import asyncio,inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock,patch
import pytest

@pytest.mark.asyncio
async def test_repositories_overlap_at_most_two_and_keep_input_order():
    from app.workflows.activities.code_analysis import analyze_code
    repos=[{'name':f'repo-{index}','url':f'https://github.com/synthetic/repo-{index}'} for index in range(4)]
    active=0;maximum=0;started=asyncio.Event()
    async def run(**kwargs):
        nonlocal active,maximum
        active+=1;maximum=max(maximum,active)
        if active==2: started.set()
        try:
            await asyncio.wait_for(started.wait(),0.3)
            await asyncio.sleep(0.01)
            return {'repo_name':kwargs['repo_info']['name'],'analysis':{},'notable_implementations':[]}
        finally:
            active-=1
    validation={'is_zero_contribution':False,'correction_applied':False,'repo_name':'synthetic'}
    with patch('app.services.github_service.GitHubService') as github,patch('app.services.code_analyzer.CodeAnalyzer'),patch('app.workflows.activities.code_analysis._run_single_repo_hybrid',side_effect=run),patch('temporalio.activity.heartbeat'):
        github.return_value.select_relevant_repos=AsyncMock(return_value=repos)
        github.validate_repo_contributions.return_value=validation
        result=await inspect.unwrap(analyze_code)([r['url'] for r in repos],{}, {})
    assert maximum==2
    assert [r['repo_name'] for r in result['repositories']]==[r['name'] for r in repos]

def test_progress_signal_is_monotonic_and_does_not_overwrite_terminal_state():
    from app.workflows.interview_workflow import InterviewGenerationWorkflow
    workflow=InterviewGenerationWorkflow()
    workflow._status='analyzing';workflow._progress=25
    workflow.code_analysis_progress(2,7)
    assert '2/7' in workflow.get_progress()['phase']
    previous=workflow.get_progress()['progress']
    workflow.code_analysis_progress(1,7)
    assert workflow.get_progress()['progress']>=previous
    assert '2/7' in workflow.get_progress()['phase']
    workflow._status='completed';workflow._current_phase='completed';workflow._progress=100
    workflow.code_analysis_progress(7,7)
    assert workflow.get_progress()=={'status':'completed','phase':'completed','progress':100}
