"""Tests for configuration module"""

import pytest

from gcommit.config import Config, find_local_config, load_config


class TestConfig:
    """Test Config dataclass"""

    def test_config_defaults(self):
        config = Config(openai_api_key='test-key')
        assert config.openai_api_key == 'test-key'
        assert config.base_url is None
        assert config.model == 'gpt-4o-mini'
        assert config.temperature == 0.3
        assert config.max_tokens == 500
        assert config.language == 'english'
        assert config.commit_format == 'conventional'
        assert config.custom_template is None

    def test_config_custom_values(self):
        config = Config(
            openai_api_key='test-key',
            base_url='https://custom.api',
            model='gpt-4o',
            temperature=0.7,
            max_tokens=1000,
            language='russian',
            commit_format='simple',
            custom_template='custom template',
        )
        assert config.base_url == 'https://custom.api'
        assert config.model == 'gpt-4o'
        assert config.temperature == 0.7
        assert config.max_tokens == 1000
        assert config.language == 'russian'
        assert config.commit_format == 'simple'
        assert config.custom_template == 'custom template'


class TestFindLocalConfig:
    """Test find_local_config function"""

    def test_no_config_found(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        assert find_local_config() is None

    def test_config_in_current_dir(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_file = tmp_path / '.gcommit.yaml'
        config_file.touch()
        assert find_local_config() == config_file

    def test_config_in_parent_dir(self, tmp_path, monkeypatch):
        (tmp_path / '.git').mkdir()
        config_file = tmp_path / '.gcommit.yaml'
        config_file.touch()
        subdir = tmp_path / 'subdir'
        subdir.mkdir()
        monkeypatch.chdir(subdir)
        assert find_local_config() == config_file


class TestLoadConfig:
    """Test load_config function"""

    def test_load_from_env(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        config_file = config_dir / 'config.yaml'
        config_file.write_text(
            """
llm:
  api_key: file-key
  model: gpt-4o
"""
        )
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.setenv('OPENAI_API_KEY', 'env-key')

        config = load_config()
        assert config.openai_api_key == 'env-key'
        assert config.model == 'gpt-4o'

    def test_cli_overrides(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        config_file = config_dir / 'config.yaml'
        config_file.write_text(
            """
llm:
  api_key: test-key
  model: gpt-4o-mini
commit:
  language: english
  format: conventional
"""
        )
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))

        config = load_config(model='gpt-4o', language='russian', commit_format='simple')
        assert config.model == 'gpt-4o'
        assert config.language == 'russian'
        assert config.commit_format == 'simple'

    def test_missing_api_key_exits(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        config_file = config_dir / 'config.yaml'
        config_file.write_text(
            """
llm:
  model: gpt-4o-mini
"""
        )
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)

        with pytest.raises(SystemExit) as exc_info:
            load_config()
        assert exc_info.value.code == 1
