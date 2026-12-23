"""Categorized resume skills must reach downstream consumers as skill names."""
import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


class DocumentSkillShapeTests(unittest.IsolatedAsyncioTestCase):
    async def test_category_labels_do_not_become_claimed_skills(self):
        from app.workflows.activities.document_analysis import analyze_documents
        from app.services.candidate_extractor import CandidateEntityExtractor

        profile = {
            "name": "Synthetic Candidate",
            "skills": {
                "languages": ["Python"],
                "frameworks": ["FastAPI"],
                "tools": ["Docker"],
                "soft_skills": [],
            },
        }
        with patch('app.services.document_parser.parse_document', new=AsyncMock(
            return_value=SimpleNamespace(text='synthetic resume', parser_used='test', sections=[])
        )), patch('app.services.cached_llm.CachedLLMService'), patch(
            'app.prompts.get_prompt_with_config', return_value=SimpleNamespace(prompt='test')
        ), patch('app.workflows.utils.run_llm_with_prompt_config_heartbeat', new=AsyncMock(
            return_value=profile
        )), patch('temporalio.activity.heartbeat'):
            result = await inspect.unwrap(analyze_documents)({'resume_path': '/tmp/synthetic.txt'})

        entities = CandidateEntityExtractor().extract(result['profile']).entities
        self.assertEqual(
            [entity.name for entity in entities if entity.entity_type == 'Skill'],
            ['Python', 'FastAPI', 'Docker'],
        )
        self.assertEqual(result['profile']['skills'], ['Python', 'FastAPI', 'Docker'])


if __name__ == '__main__':
    unittest.main()
