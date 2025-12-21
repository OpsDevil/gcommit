"""Tests for doctor diagnostic module"""

from unittest.mock import MagicMock, patch

from gcommit.doctor import (
    CheckResult,
    check_api_auth,
    check_api_key,
    check_base_url,
    check_config,
    check_git,
    run_doctor,
)


class TestCheckResult:
    """Test CheckResult dataclass"""

    def test_check_result_passed(self):
        result = CheckResult('Test', True, 'everything ok')
        assert result.name == 'Test'
        assert result.passed is True
        assert result.message == 'everything ok'
        assert result.hint is None

    def test_check_result_failed_with_hint(self):
        result = CheckResult('Test', False, 'failed', 'try this fix')
        assert result.passed is False
        assert result.hint == 'try this fix'


class TestCheckGit:
    """Test check_git function"""

    def test_git_found(self, monkeypatch):
        monkeypatch.setattr('shutil.which', lambda x: '/usr/bin/git')
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout='git version 2.50.0')
            result = check_git()
            assert result.passed is True
            assert 'git version' in result.message
            assert '/usr/bin/git' in result.message

    def test_git_not_found(self, monkeypatch):
        monkeypatch.setattr('shutil.which', lambda x: None)
        result = check_git()
        assert result.passed is False
        assert 'not found' in result.message
        assert result.hint is not None


class TestCheckConfig:
    """Test check_config function"""

    def test_global_config_found(self, tmp_path, monkeypatch):
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').touch()
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = check_config()
        assert result.passed is True
        assert 'global' in result.message

    def test_local_config_found(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        (tmp_path / '.gcommit.yaml').touch()
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))

        result = check_config()
        assert result.passed is True
        assert 'local' in result.message

    def test_no_config_found(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))

        result = check_config()
        assert result.passed is False
        assert 'no config file found' in result.message
        assert result.hint is not None


class TestCheckApiKey:
    """Test check_api_key function"""

    def test_api_key_from_env(self, monkeypatch, tmp_path):
        monkeypatch.setenv('OPENAI_API_KEY', 'sk-test123456789abcdef')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = check_api_key()
        assert result.passed is True
        assert 'sk-' in result.message
        assert 'cdef' in result.message
        assert 'env' in result.message

    def test_api_key_from_config(self, tmp_path, monkeypatch):
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text('llm:\n  api_key: sk-configkey123456789')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = check_api_key()
        assert result.passed is True
        assert 'global config' in result.message

    def test_api_key_placeholder_detected(self, tmp_path, monkeypatch):
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text('llm:\n  api_key: sk-your-key-here')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = check_api_key()
        assert result.passed is False
        assert 'placeholder' in result.message

    def test_api_key_not_configured(self, tmp_path, monkeypatch):
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = check_api_key()
        assert result.passed is False
        assert 'not configured' in result.message


class TestCheckBaseUrl:
    """Test check_base_url function"""

    def test_default_url_reachable(self, tmp_path, monkeypatch):
        monkeypatch.delenv('OPENAI_BASE_URL', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_urlopen.return_value.__enter__ = MagicMock()
            mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)
            result = check_base_url()
            assert result.passed is True
            assert 'api.openai.com' in result.message
            assert 'default' in result.message

    def test_custom_url_from_env(self, tmp_path, monkeypatch):
        monkeypatch.setenv('OPENAI_BASE_URL', 'https://custom.api.com/v1')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_urlopen.return_value.__enter__ = MagicMock()
            mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)
            result = check_base_url()
            assert result.passed is True
            assert 'custom.api.com' in result.message
            assert 'env' in result.message

    def test_url_unreachable(self, tmp_path, monkeypatch):
        import urllib.error

        monkeypatch.setenv('OPENAI_BASE_URL', 'https://unreachable.test')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_urlopen.side_effect = urllib.error.URLError('Connection refused')
            result = check_base_url()
            assert result.passed is False
            assert 'unreachable' in result.message


class TestCheckApiAuth:
    """Test check_api_auth function"""

    def test_auth_valid(self, tmp_path, monkeypatch):
        monkeypatch.setenv('OPENAI_API_KEY', 'sk-validkey123')
        monkeypatch.delenv('OPENAI_BASE_URL', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with patch('gcommit.doctor.OpenAI') as mock_openai:
            mock_client = MagicMock()
            mock_client.models.list.return_value = [MagicMock() for _ in range(10)]
            mock_openai.return_value = mock_client
            result = check_api_auth()
            assert result.passed is True
            assert 'valid' in result.message
            assert '10 models' in result.message

    def test_auth_skipped_no_key(self, tmp_path, monkeypatch):
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = check_api_auth()
        assert result.passed is False
        assert 'skipped' in result.message

    def test_auth_invalid_key(self, tmp_path, monkeypatch):
        monkeypatch.setenv('OPENAI_API_KEY', 'sk-invalidkey')
        monkeypatch.delenv('OPENAI_BASE_URL', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with patch('gcommit.doctor.OpenAI') as mock_openai:
            mock_openai.return_value.models.list.side_effect = Exception('Invalid API key')
            result = check_api_auth()
            assert result.passed is False
            assert 'invalid API key' in result.message


class TestRunDoctor:
    """Test run_doctor function"""

    def test_all_checks_pass(self, tmp_path, monkeypatch, capsys):
        # Setup passing environment
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text('llm:\n  api_key: sk-validkey123456789')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.setenv('OPENAI_API_KEY', 'sk-validkey123456789')
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with (
            patch('shutil.which', return_value='/usr/bin/git'),
            patch('subprocess.run', return_value=MagicMock(returncode=0, stdout='git version 2.50.0')),
            patch('urllib.request.urlopen'),
            patch('gcommit.doctor.OpenAI') as mock_openai,
        ):
            mock_openai.return_value.models.list.return_value = [MagicMock()]
            result = run_doctor()

        assert result is True
        captured = capsys.readouterr()
        assert 'All checks passed' in captured.out

    def test_some_checks_fail(self, tmp_path, monkeypatch, capsys):
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with (
            patch('shutil.which', return_value='/usr/bin/git'),
            patch('subprocess.run', return_value=MagicMock(returncode=0, stdout='git version 2.50.0')),
        ):
            result = run_doctor()

        assert result is False
        captured = capsys.readouterr()
        assert 'Some checks failed' in captured.out
        assert 'Hints' in captured.out
