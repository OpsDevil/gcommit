"""
CLI interface for AI-powered git commit message generator.
"""

import os
import subprocess
import sys
import tempfile

import typer

from gcommit.config import load_config
from gcommit.git_ops import get_git_changes, make_commit
from gcommit.llm import generate_commit_message


app = typer.Typer(help='AI-powered git commit message generator')


def cli():
    """CLI interface"""
    app()


def _get_editor() -> str:
    """Find editor using git's priority order"""
    if git_editor := os.getenv('GIT_EDITOR'):
        return git_editor
    try:
        result = subprocess.run(['git', 'config', 'core.editor'], capture_output=True, text=True, check=False)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except FileNotFoundError:
        pass
    if visual := os.getenv('VISUAL'):
        return visual
    if editor := os.getenv('EDITOR'):
        return editor
    return 'vim'


def _edit_in_editor(message: str) -> str | None:
    """Open editor to edit commit message"""
    editor = _get_editor()

    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', suffix='.txt', delete=False) as f:
        f.write(message)
        tmp_path = f.name
    try:
        subprocess.run([editor, tmp_path], check=False)
        with open(tmp_path, 'r', encoding='utf-8') as f:
            edited = f.read().strip()
        return edited or None
    finally:
        try:
            os.remove(tmp_path)
        except FileNotFoundError:
            pass


def _interactive_confirm(message: str) -> tuple[str | None, bool]:
    """
    Ask user to confirm or edit commit message

    Returns:
        Tuple of (final_message, is_cancelled). If cancelled, first element is None.
    """
    typer.secho('[y]', fg=typer.colors.GREEN, bold=True, nl=False)
    typer.echo('es / ', nl=False)
    typer.secho('[n]', fg=typer.colors.RED, bold=True, nl=False)
    typer.echo('o / ', nl=False)
    typer.secho('[e]', fg=typer.colors.BLUE, bold=True, nl=False)
    typer.echo('dit: ', nl=False)
    choice = input().strip().lower()
    if choice in ('y', 'yes'):
        return message, False
    if choice in ('n', 'no'):
        return None, True
    if choice in ('e', 'edit'):
        typer.secho('📄 Opening editor...', fg=typer.colors.CYAN)
        edited = _edit_in_editor(message)
        if edited:
            return edited, False
    return None, True


@app.command()
def main(
    auto: bool = typer.Option(False, '--auto', help='Auto-commit without confirmation'),
    commit_format: str | None = typer.Option(None, '--format', help='Commit format (conventional or simple)'),
    config_file: str | None = typer.Option(None, '--config', help='Path to config file'),
    edit: bool = typer.Option(False, '--edit', help='Open editor to edit generated message'),
    language: str | None = typer.Option(None, '--language', help='Commit message language (e.g., english, russian)'),
    message: str | None = typer.Option(None, '-m', '--message', help='User hint for commit message'),
    model: str | None = typer.Option(None, '--model', help='LLM model to use (e.g., gpt-4o-mini)'),
    verbose: bool = typer.Option(False, '--verbose', help='Show detailed information'),
):
    """Generate and commit with AI-generated message"""
    if auto and edit:
        typer.secho('Options --auto and --edit are mutually exclusive.', fg=typer.colors.RED)
        sys.exit(1)

    try:
        config = load_config(config_path=config_file, model=model, language=language, commit_format=commit_format)
    except SystemExit:
        return
    except Exception as e:
        typer.secho(f'Error loading config: {e}', fg=typer.colors.RED)
        sys.exit(1)

    typer.secho('🔍 Analyzing changes...', fg=typer.colors.CYAN)
    changes = get_git_changes()
    if verbose:
        typer.echo(f'[DEBUG] Found {len(changes.staged_files)} staged files')
        typer.echo(f'[DEBUG] Diff: {len(changes.diff)} characters')

    generated_message = generate_commit_message(
        changes.staged_files, changes.diff, changes.branch, config, user_hint=message, verbose=verbose
    )
    if not generated_message.strip():
        typer.secho('Generated empty message.', fg=typer.colors.RED)
        sys.exit(1)
    typer.secho('\n📝 Proposed commit message:', fg=typer.colors.YELLOW, bold=True)
    for line in generated_message.split('\n'):
        typer.echo(f'   {line}')
    typer.echo()

    final_message: str | None = None
    if auto:
        final_message = generated_message
    elif edit:
        edited_message = _edit_in_editor(generated_message)
        if not edited_message:
            typer.secho('✗ Commit cancelled (empty message).', fg=typer.colors.RED)
            sys.exit(1)
        final_message = edited_message
    else:
        final_message, is_user_cancelled = _interactive_confirm(generated_message)
        if not final_message:
            if is_user_cancelled:
                typer.secho('✗ Commit cancelled.', fg=typer.colors.RED)
            else:
                typer.secho('✗ Commit cancelled (empty message).', fg=typer.colors.RED)
            sys.exit(1)

    make_commit(final_message)
    typer.secho('✓ Committed successfully', fg=typer.colors.GREEN, bold=True)


if __name__ == '__main__':
    app()
