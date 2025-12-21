"""Tests for main CLI module"""

from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from gcommit.main import _get_app_version, app


runner = CliRunner()


class TestVersion:
    """Test version functionality"""

    def test_get_app_version_success(self):
        with patch('gcommit.main.get_version', return_value='1.2.3'):
            version = _get_app_version()
            assert version == '1.2.3'

    def test_get_app_version_fallback(self):
        with patch('gcommit.main.get_version', side_effect=Exception('Not found')):
            version = _get_app_version()
            assert version == 'unknown'

    def test_version_flag(self):
        result = runner.invoke(app, ['--version'])
        assert result.exit_code == 0
        assert 'gcommit' in result.stdout

    def test_version_short_flag(self):
        result = runner.invoke(app, ['-v'])
        assert result.exit_code == 0
        assert 'gcommit' in result.stdout


class TestDoctorCommand:
    """Test doctor command"""

    def test_doctor_success(self, tmp_path, monkeypatch):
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
            result = runner.invoke(app, ['doctor'])

        assert result.exit_code == 0
        assert 'All checks passed' in result.stdout

    def test_doctor_failure(self, tmp_path, monkeypatch):
        monkeypatch.delenv('OPENAI_API_KEY', raising=False)
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'nonexistent'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        with (
            patch('shutil.which', return_value='/usr/bin/git'),
            patch('subprocess.run', return_value=MagicMock(returncode=0, stdout='git version 2.50.0')),
        ):
            result = runner.invoke(app, ['doctor'])

        assert result.exit_code == 1
        assert 'Some checks failed' in result.stdout


class TestCompletionCommand:
    """Test completion command"""

    def test_completion_show(self):
        result = runner.invoke(app, ['completion', '--show'])
        assert result.exit_code == 0
        # Should contain shell completion script
        assert 'gcommit' in result.stdout.lower() or 'complete' in result.stdout.lower()

    def test_completion_show_bash(self):
        result = runner.invoke(app, ['completion', '--show', '--shell', 'bash'])
        assert result.exit_code == 0
        assert 'bash' in result.stdout.lower() or 'complete' in result.stdout.lower()

    def test_completion_show_zsh(self):
        result = runner.invoke(app, ['completion', '--show', '--shell', 'zsh'])
        assert result.exit_code == 0
        assert 'compdef' in result.stdout or 'zsh' in result.stdout.lower()

    def test_completion_show_fish(self):
        result = runner.invoke(app, ['completion', '--show', '--shell', 'fish'])
        assert result.exit_code == 0
        # Fish completions have specific syntax
        assert 'complete' in result.stdout.lower()

    def test_completion_unsupported_shell(self):
        result = runner.invoke(app, ['completion', '--show', '--shell', 'powershell'])
        assert result.exit_code == 1
        assert 'Unsupported shell' in result.stdout

    def test_completion_default_shows_hint(self, monkeypatch):
        monkeypatch.setenv('SHELL', '/bin/zsh')
        result = runner.invoke(app, ['completion'])
        assert result.exit_code == 0
        assert 'To install' in result.stdout or 'compdef' in result.stdout

    def test_completion_install(self, tmp_path, monkeypatch):
        home = tmp_path / 'home'
        home.mkdir()
        monkeypatch.setattr('os.path.expanduser', lambda x: str(home) if x == '~' else x)
        monkeypatch.setenv('SHELL', '/bin/zsh')

        result = runner.invoke(app, ['completion', '--install', '--shell', 'zsh'])
        assert result.exit_code == 0
        assert 'installed' in result.stdout.lower()

        zshrc = home / '.zshrc'
        assert zshrc.exists()
        content = zshrc.read_text()
        assert '# gcommit completion' in content

    def test_completion_install_already_installed(self, tmp_path, monkeypatch):
        home = tmp_path / 'home'
        home.mkdir()
        zshrc = home / '.zshrc'
        zshrc.write_text('# gcommit completion\n# existing completion')
        monkeypatch.setattr('os.path.expanduser', lambda x: str(home) if x == '~' else x)
        monkeypatch.setenv('SHELL', '/bin/zsh')

        result = runner.invoke(app, ['completion', '--install', '--shell', 'zsh'])
        assert result.exit_code == 0

    def test_completion_show_and_install(self, tmp_path, monkeypatch):
        """Test that --show and --install work together (bug fix verification)"""
        home = tmp_path / 'home'
        home.mkdir()
        monkeypatch.setattr('os.path.expanduser', lambda x: str(home) if x == '~' else x)
        monkeypatch.setenv('SHELL', '/bin/zsh')

        result = runner.invoke(app, ['completion', '--show', '--install', '--shell', 'zsh'])
        assert result.exit_code == 0
        # Should show completion script
        assert 'compdef' in result.stdout or 'complete' in result.stdout.lower()
        # AND install it
        assert 'installed' in result.stdout.lower()
        zshrc = home / '.zshrc'
        assert zshrc.exists()
        content = zshrc.read_text()
        assert '# gcommit completion' in content
        assert 'compdef' in content


class TestCommitCommand:
    """Test commit command"""

    def test_commit_help(self):
        result = runner.invoke(app, ['commit', '--help'])
        assert result.exit_code == 0
        assert 'Generate and commit' in result.stdout

    def test_commit_auto_and_edit_mutually_exclusive(self, tmp_path, monkeypatch):
        config_dir = tmp_path / '.config' / 'gcommit'
        config_dir.mkdir(parents=True)
        (config_dir / 'config.yaml').write_text('llm:\n  api_key: sk-test')
        monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / '.config'))
        monkeypatch.chdir(tmp_path)
        (tmp_path / '.git').mkdir()

        result = runner.invoke(app, ['commit', '--auto', '--edit'])
        assert result.exit_code == 1
        assert 'mutually exclusive' in result.stdout


class TestCliDefaultCommand:
    """Test that gcommit without subcommand runs commit"""

    def test_help_shows_commands(self):
        result = runner.invoke(app, ['--help'])
        assert result.exit_code == 0
        assert 'commit' in result.stdout
        assert 'doctor' in result.stdout
        assert 'completion' in result.stdout


class TestEditorFunctions:
    """Test editor-related functions"""

    def test_get_editor_git_editor_env(self, monkeypatch):
        from gcommit.main import _get_editor

        monkeypatch.setenv('GIT_EDITOR', 'nano')
        assert _get_editor() == 'nano'

    def test_get_editor_visual_env(self, monkeypatch):
        from gcommit.main import _get_editor

        monkeypatch.delenv('GIT_EDITOR', raising=False)
        monkeypatch.setenv('VISUAL', 'code')
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout='')
            assert _get_editor() == 'code'

    def test_get_editor_editor_env(self, monkeypatch):
        from gcommit.main import _get_editor

        monkeypatch.delenv('GIT_EDITOR', raising=False)
        monkeypatch.delenv('VISUAL', raising=False)
        monkeypatch.setenv('EDITOR', 'emacs')
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout='')
            assert _get_editor() == 'emacs'

    def test_get_editor_default_vim(self, monkeypatch):
        from gcommit.main import _get_editor

        monkeypatch.delenv('GIT_EDITOR', raising=False)
        monkeypatch.delenv('VISUAL', raising=False)
        monkeypatch.delenv('EDITOR', raising=False)
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout='')
            assert _get_editor() == 'vim'

    def test_get_editor_from_git_config(self, monkeypatch):
        from gcommit.main import _get_editor

        monkeypatch.delenv('GIT_EDITOR', raising=False)
        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout='nvim\n')
            assert _get_editor() == 'nvim'


class TestInteractiveConfirm:
    """Test interactive confirmation"""

    def test_confirm_yes(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'y')
        result, cancelled = _interactive_confirm('test message')
        assert result == 'test message'
        assert cancelled is False

    def test_confirm_yes_full(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'yes')
        result, cancelled = _interactive_confirm('test message')
        assert result == 'test message'
        assert cancelled is False

    def test_confirm_no(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'n')
        result, cancelled = _interactive_confirm('test message')
        assert result is None
        assert cancelled is True

    def test_confirm_no_full(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'no')
        result, cancelled = _interactive_confirm('test message')
        assert result is None
        assert cancelled is True

    def test_confirm_invalid_input(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'invalid')
        result, cancelled = _interactive_confirm('test message')
        assert result is None
        assert cancelled is True

    def test_confirm_edit(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'e')
        with patch('gcommit.main._edit_in_editor', return_value='edited message'):
            result, cancelled = _interactive_confirm('test message')
            assert result == 'edited message'
            assert cancelled is False

    def test_confirm_edit_cancelled(self, monkeypatch):
        from gcommit.main import _interactive_confirm

        monkeypatch.setattr('builtins.input', lambda: 'edit')
        with patch('gcommit.main._edit_in_editor', return_value=None):
            result, cancelled = _interactive_confirm('test message')
            assert result is None
            assert cancelled is True


class TestEditInEditor:
    """Test _edit_in_editor function"""

    def test_edit_success(self, tmp_path, monkeypatch):
        from gcommit.main import _edit_in_editor

        # Mock editor that just returns the file contents
        def mock_editor_run(args, check):
            # Write edited content to the temp file
            with open(args[1], 'w') as f:
                f.write('edited message')

        monkeypatch.setattr('gcommit.main._get_editor', lambda: 'test-editor')
        with patch('subprocess.run', side_effect=mock_editor_run):
            result = _edit_in_editor('original message')
            assert result == 'edited message'

    def test_edit_empty_returns_none(self, tmp_path, monkeypatch):
        from gcommit.main import _edit_in_editor

        def mock_editor_run(args, check):
            with open(args[1], 'w') as f:
                f.write('')

        monkeypatch.setattr('gcommit.main._get_editor', lambda: 'test-editor')
        with patch('subprocess.run', side_effect=mock_editor_run):
            result = _edit_in_editor('original message')
            assert result is None


class TestCliSubcommands:
    """Test CLI subcommand detection"""

    def test_cli_function_exists(self):
        from gcommit.main import cli

        assert callable(cli)

    def test_subcommands_list(self):
        from gcommit.main import _SUBCOMMANDS

        assert 'commit' in _SUBCOMMANDS
        assert 'doctor' in _SUBCOMMANDS
        assert 'completion' in _SUBCOMMANDS
