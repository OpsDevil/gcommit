"""Tests for LLM module"""

from unittest.mock import MagicMock, patch

import pytest

from gcommit.config import Config
from gcommit.llm import build_prompt, clean_markdown_code_blocks, generate_commit_message, load_prompt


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


class TestGenerateCommitMessage:
    """Test generate_commit_message function"""

    def test_success(self):
        config = Config(
            openai_api_key='test-key',
            model='gpt-4o-mini',
            temperature=0.3,
            max_tokens=500,
        )

        with patch('gcommit.llm.OpenAI') as mock_openai:
            mock_client = MagicMock()
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = 'feat: add new feature'
            mock_response.usage = MagicMock(total_tokens=100, prompt_tokens=80, completion_tokens=20)
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            result = generate_commit_message(
                staged_files=['file.py'],
                diff='diff content',
                branch_name='main',
                config=config,
            )

            assert result == 'feat: add new feature'
            mock_client.chat.completions.create.assert_called_once()

    def test_success_verbose(self, capsys):
        config = Config(
            openai_api_key='test-key',
            model='gpt-4o-mini',
            temperature=0.3,
            max_tokens=500,
        )

        with patch('gcommit.llm.OpenAI') as mock_openai:
            mock_client = MagicMock()
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = 'feat: add new feature'
            mock_response.usage = MagicMock(total_tokens=100, prompt_tokens=80, completion_tokens=20)
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            result = generate_commit_message(
                staged_files=['file.py'],
                diff='diff content',
                branch_name='main',
                config=config,
                verbose=True,
            )

            assert result == 'feat: add new feature'
            captured = capsys.readouterr()
            assert '[DEBUG]' in captured.out
            assert 'Tokens' in captured.out

    def test_api_error_exits(self):
        config = Config(
            openai_api_key='test-key',
            model='gpt-4o-mini',
        )

        with patch('gcommit.llm.OpenAI') as mock_openai:
            mock_openai.return_value.chat.completions.create.side_effect = Exception('API Error')

            with pytest.raises(SystemExit) as exc_info:
                generate_commit_message(
                    staged_files=['file.py'],
                    diff='diff content',
                    branch_name='main',
                    config=config,
                )
            assert exc_info.value.code == 1

    def test_removes_markdown_code_blocks(self):
        config = Config(
            openai_api_key='test-key',
            model='gpt-4o-mini',
        )

        with patch('gcommit.llm.OpenAI') as mock_openai:
            mock_client = MagicMock()
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = '```\nfeat: add feature\n```'
            mock_response.usage = MagicMock(total_tokens=100, prompt_tokens=80, completion_tokens=20)
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            result = generate_commit_message(
                staged_files=['file.py'],
                diff='diff content',
                branch_name='main',
                config=config,
            )

            assert result == 'feat: add feature'

    def test_with_base_url(self):
        config = Config(
            openai_api_key='test-key',
            base_url='https://custom.api.com/v1',
            model='gpt-4o-mini',
        )

        with patch('gcommit.llm.OpenAI') as mock_openai:
            mock_client = MagicMock()
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = 'feat: add feature'
            mock_response.usage = MagicMock(total_tokens=100, prompt_tokens=80, completion_tokens=20)
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            generate_commit_message(
                staged_files=['file.py'],
                diff='diff content',
                branch_name='main',
                config=config,
            )

            mock_openai.assert_called_once_with(api_key='test-key', base_url='https://custom.api.com/v1')
