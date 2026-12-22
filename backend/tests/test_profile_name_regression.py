from unittest.mock import AsyncMock, MagicMock, patch
import pytest

@pytest.mark.asyncio
@pytest.mark.parametrize('profile,linkedin,expected',[
    ({'name':None},{'full_name':'LinkedIn Name'},'LinkedIn Name'),
    ({'name':None},{'full_name':None},'Unknown'),
    ({'name':''},{},'Unknown'),
    ({'name':'Resume Name'},{'full_name':'LinkedIn Name'},'Resume Name'),
])
async def test_nullable_extracted_name_uses_available_source(profile,linkedin,expected):
    from app.workflows.activities.profile_builder import build_candidate_profile
    session=MagicMock()
    normalizer=MagicMock();normalizer.unify_from_sources=AsyncMock(return_value=[])
    with patch('app.core.database.async_session') as sessions,patch('app.services.skill_normalizer.SkillNormalizer',return_value=normalizer):
        sessions.return_value.__aenter__=AsyncMock(return_value=session)
        sessions.return_value.__aexit__=AsyncMock(return_value=False)
        result=await build_candidate_profile({'linkedin_profile':linkedin,'raw_input':{}},{'profile':profile},None)
    assert result['name']==expected
