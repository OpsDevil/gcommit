"""Tests for LLM module"""

import pytest

from gcommit.config import Config
from gcommit.llm import build_prompt, clean_markdown_code_blocks, load_prompt


class TestLoadPrompt:
    """Test load_prompt function"""

    def test_load_conventional_prompt(self):
        prompt = load_prompt('conventional')
        assert 'Conventional Commits' in prompt
        assert 'feat:' in prompt

    def test_load_simple_prompt(self):
        prompt = load_prompt('simple')
        assert 'simple' in prompt.lower()
        assert 'imperative mood' in prompt.lower()

    def test_load_base_prompt(self):
        prompt = load_prompt('base')
        assert '{language}' in prompt
        assert '{diff}' in prompt

    def test_fallback_to_conventional(self):
        prompt = load_prompt('nonexistent_format')
        assert 'Conventional Commits' in prompt


class TestBuildPrompt:
    """Test build_prompt function"""

    def test_build_prompt_basic(self):
        config = Config(
            openai_api_key='test',
            language='english',
            commit_format='conventional',
        )
        prompt = build_prompt(
            staged_files=['file1.py', 'file2.py'],
            diff='diff content here',
            branch_name='main',
            config=config,
        )
        assert 'english' in prompt.lower()
        assert 'file1.py' in prompt
        assert 'file2.py' in prompt
        assert 'diff content here' in prompt
        assert 'main' in prompt

    def test_build_prompt_with_user_hint(self):
        config = Config(
            openai_api_key='test',
            language='english',
            commit_format='simple',
        )
        prompt = build_prompt(
            staged_files=['file.py'],
            diff='diff',
            branch_name='feature',
            config=config,
            user_hint='fixing memory leak',
        )
        assert 'fixing memory leak' in prompt
        assert 'User context' in prompt

    def test_build_prompt_custom_format_without_template_exits(self):
        config = Config(
            openai_api_key='test',
            commit_format='custom',
            custom_template=None,
        )
        with pytest.raises(SystemExit) as exc_info:
            build_prompt(
                staged_files=['file.py'],
                diff='diff',
                branch_name='main',
                config=config,
            )
        assert exc_info.value.code == 1

    def test_build_prompt_custom_format_with_template(self):
        config = Config(
            openai_api_key='test',
            commit_format='custom',
            custom_template='[{type}] {subject}',
        )
        prompt = build_prompt(
            staged_files=['file.py'],
            diff='diff',
            branch_name='main',
            config=config,
        )
        assert '[{type}] {subject}' in prompt


class TestCleanMarkdownCodeBlocks:
    """Test clean_markdown_code_blocks function"""

    def test_removes_code_block_markers(self):
        text = '```\nfeat: add feature\n\nSome body text.\n```'
        result = clean_markdown_code_blocks(text)
        assert result == 'feat: add feature\n\nSome body text.'

    def test_removes_code_block_with_language(self):
        text = '```text\nfeat: add feature\n```'
        result = clean_markdown_code_blocks(text)
        assert result == 'feat: add feature'

    def test_preserves_regular_text(self):
        text = 'feat: add feature\n\nSome body text.'
        result = clean_markdown_code_blocks(text)
        assert result == text

    def test_handles_empty_string(self):
        assert clean_markdown_code_blocks('') == ''

    def test_strips_whitespace(self):
        text = '  \n  feat: add feature  \n  '
        result = clean_markdown_code_blocks(text)
        assert result == 'feat: add feature'
