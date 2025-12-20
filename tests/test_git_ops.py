"""Tests for git operations module"""

import subprocess
from unittest.mock import MagicMock

import pytest

from gcommit.git_ops import (
    GitChanges,
    check_git_repo,
    get_current_branch,
    get_diff,
    get_staged_files,
)


class TestCheckGitRepo:
    """Test check_git_repo function"""

    def test_is_git_repo(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.return_value = MagicMock(returncode=0)

        assert check_git_repo() is True
        mock_run.assert_called_once_with(
            ['git', 'rev-parse', '--git-dir'],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_not_git_repo(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.return_value = MagicMock(returncode=128)

        assert check_git_repo() is False


class TestGetStagedFiles:
    """Test get_staged_files function"""

    def test_returns_staged_files(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout='file1.py\nfile2.py\ndir/file3.py\n',
        )

        files = get_staged_files()
        assert files == ['file1.py', 'file2.py', 'dir/file3.py']

    def test_empty_staged_files(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.return_value = MagicMock(returncode=0, stdout='')

        files = get_staged_files()
        assert files == []

    def test_git_error_exits(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.side_effect = subprocess.CalledProcessError(1, 'git')

        with pytest.raises(SystemExit) as exc_info:
            get_staged_files()
        assert exc_info.value.code == 1


class TestGetDiff:
    """Test get_diff function"""

    def test_returns_diff(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        diff_content = 'diff --git a/file.py b/file.py\n+new line'
        mock_run.return_value = MagicMock(returncode=0, stdout=diff_content)

        diff = get_diff()
        assert diff == diff_content


class TestGetCurrentBranch:
    """Test get_current_branch function"""

    def test_returns_branch_name(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.return_value = MagicMock(returncode=0, stdout='feature/test-branch\n')

        branch = get_current_branch()
        assert branch == 'feature/test-branch'

    def test_returns_unknown_on_error(self, mocker):
        mock_run = mocker.patch('gcommit.git_ops.subprocess.run')
        mock_run.side_effect = subprocess.CalledProcessError(1, 'git')

        branch = get_current_branch()
        assert branch == 'unknown'


class TestGitChanges:
    """Test GitChanges dataclass"""

    def test_git_changes_creation(self):
        changes = GitChanges(
            staged_files=['file1.py', 'file2.py'],
            diff='diff content',
            branch='main',
        )
        assert changes.staged_files == ['file1.py', 'file2.py']
        assert changes.diff == 'diff content'
        assert changes.branch == 'main'
