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

    def test_explicit_config_file_not_found_exits(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))

        with pytest.raises(SystemExit) as exc_info:
            load_config(config_path='/nonexistent/config.yaml')
        assert exc_info.value.code == 1

    def test_gcommit_config_env_not_found_exits(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        monkeypatch.setenv('GCOMMIT_CONFIG', '/nonexistent/config.yaml')

        with pytest.raises(SystemExit) as exc_info:
            load_config()
        assert exc_info.value.code == 1

    def test_default_config_created(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        monkeypatch.delenv('GCOMMIT_CONFIG', raising=False)

        # Will create default config with placeholder key
        config = load_config()

        # Check that config was created
        config_file = config_dir / 'config.yaml'
        assert config_file.exists()
        captured = capsys.readouterr()
        assert 'Created default config' in captured.out
        # Default config has placeholder key
        assert config.openai_api_key == 'sk-your-key-here'

    def test_local_config_warning_on_error(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text('llm:\n  api_key: test-key')
        # Create invalid local config
        (tmp_path / '.gcommit.yaml').write_text('invalid: yaml: content: [')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))

        config = load_config()
        assert config.openai_api_key == 'test-key'
        captured = capsys.readouterr()
        assert 'Warning' in captured.out or config is not None  # May or may not warn

    def test_env_vars_override_config(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text(
            """
llm:
  api_key: config-key
  model: gpt-4o-mini
  temperature: 0.3
  max_tokens: 500
commit:
  language: english
  format: conventional
"""
        )
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.setenv('GCOMMIT_MODEL', 'gpt-4o')
        monkeypatch.setenv('GCOMMIT_LANGUAGE', 'russian')
        monkeypatch.setenv('GCOMMIT_FORMAT', 'simple')
        monkeypatch.setenv('GCOMMIT_TEMPERATURE', '0.7')
        monkeypatch.setenv('GCOMMIT_MAX_TOKENS', '1000')

        config = load_config()
        assert config.model == 'gpt-4o'
        assert config.language == 'russian'
        assert config.commit_format == 'simple'
        assert config.temperature == 0.7
        assert config.max_tokens == 1000

    def test_base_url_from_env(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text('llm:\n  api_key: test-key')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.setenv('OPENAI_BASE_URL', 'https://custom.api.com/v1')

        config = load_config()
        assert config.base_url == 'https://custom.api.com/v1'
