"""
CLI interface for AI-powered git commit message generator.
"""

import os
import subprocess
import sys
import tempfile
from importlib.metadata import version as get_version

import typer

from gcommit.config import load_config
from gcommit.doctor import run_doctor
from gcommit.git_ops import get_git_changes, make_commit
from gcommit.llm import generate_commit_message


def _get_app_version() -> str:
    """Get application version from package metadata."""
    try:
        return get_version('gcommit')
    except Exception:  # noqa: BLE001
        return 'unknown'


def _version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        typer.echo(f'gcommit {_get_app_version()}')
        raise typer.Exit()


app = typer.Typer(help='AI-powered git commit message generator')


@app.callback()
def callback(
    version: bool = typer.Option(  # noqa: ARG001
        None, '--version', '-v', callback=_version_callback, is_eager=True, help='Show version and exit'
    ),
) -> None:
    """AI-powered git commit message generator."""


# Subcommands that should not be auto-replaced with 'commit'
_SUBCOMMANDS = {'commit', 'doctor', 'completion'}


def cli():
    """CLI interface"""
    # Default to 'commit' command if no subcommand provided (backwards compatibility)
    if len(sys.argv) >= 2:
        first_arg = sys.argv[1]
        # Check if first arg is an option (starts with -) or not a known subcommand
        if first_arg not in _SUBCOMMANDS and not first_arg.startswith('-'):
            # Unknown arg - let typer handle the error
            pass
        elif first_arg.startswith('-') and first_arg not in ('-v', '--version', '-h', '--help'):
            # Option for commit command, inject 'commit'
            sys.argv.insert(1, 'commit')
    elif len(sys.argv) == 1:
        # No args at all, default to commit
        sys.argv.append('commit')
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


@app.command(name='commit')
def commit(
    auto: bool = typer.Option(False, '--auto', help='Auto-commit without confirmation'),
    commit_format: str | None = typer.Option(None, '--format', help='Commit format (conventional or simple)'),
    config_file: str | None = typer.Option(None, '--config', help='Path to config file'),
    edit: bool = typer.Option(False, '--edit', help='Open editor to edit generated message'),
    language: str | None = typer.Option(None, '--language', help='Commit message language (e.g., english, russian)'),
    message: str | None = typer.Option(None, '-m', '--message', help='User hint for commit message'),
    model: str | None = typer.Option(None, '--model', help='LLM model to use (e.g., gpt-4o-mini)'),
    verbose: bool = typer.Option(False, '--verbose', help='Show detailed information'),
) -> None:
    """Generate and commit with AI-generated message."""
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


@app.command()
def doctor(
    verbose: bool = typer.Option(False, '--verbose', help='Show detailed diagnostic information'),
) -> None:
    """Check configuration, API keys, and connectivity."""
    success = run_doctor(verbose=verbose)
    if not success:
        sys.exit(1)


@app.command()
def completion(
    install: bool = typer.Option(False, '--install', help='Install completion for current shell'),
    show: bool = typer.Option(False, '--show', help='Show completion script'),
    shell: str = typer.Option(None, '--shell', help='Shell type: bash, zsh, fish'),
) -> None:
    """Manage shell autocompletion."""
    import click.shell_completion as shell_complete
    from typer.main import get_command

    click_app = get_command(app)

    # Detect shell if not specified
    if not shell:
        shell_env = os.getenv('SHELL', '')
        if 'zsh' in shell_env:
            shell = 'zsh'
        elif 'fish' in shell_env:
            shell = 'fish'
        else:
            shell = 'bash'

    shell_classes = {
        'bash': shell_complete.BashComplete,
        'zsh': shell_complete.ZshComplete,
        'fish': shell_complete.FishComplete,
    }

    if shell not in shell_classes:
        typer.secho(f'Unsupported shell: {shell}', fg=typer.colors.RED)
        typer.echo('Supported shells: bash, zsh, fish')
        sys.exit(1)

    shell_class = shell_classes[shell]
    comp = shell_class(click_app, {}, 'gcommit', '_GCOMMIT_COMPLETE')
    script = comp.source()

    # Show script when: --show passed, or neither flag passed (default help behavior)
    should_show = show or not install
    if should_show:
        typer.echo(script)
        if not show and not install:  # default mode - show hints
            typer.echo()
            typer.secho('# To install, run:', fg=typer.colors.CYAN)
            if shell == 'bash':
                typer.echo('#   gcommit completion --install >> ~/.bashrc')
            elif shell == 'zsh':
                typer.echo('#   gcommit completion --install >> ~/.zshrc')
            elif shell == 'fish':
                typer.echo('#   gcommit completion --install > ~/.config/fish/completions/gcommit.fish')
        if not install:
            return

    # Install completion (executes if --install passed, regardless of --show)
    if install:
        home = os.path.expanduser('~')
        rc_files = {
            'bash': os.path.join(home, '.bashrc'),
            'zsh': os.path.join(home, '.zshrc'),
            'fish': os.path.join(home, '.config', 'fish', 'completions', 'gcommit.fish'),
        }
        rc_file = rc_files[shell]

        if shell == 'fish':
            os.makedirs(os.path.dirname(rc_file), exist_ok=True)

        # Check if already installed
        marker = '# gcommit completion'
        if os.path.exists(rc_file):
            with open(rc_file, encoding='utf-8') as f:
                if marker in f.read():
                    typer.secho(f'Completion already installed in {rc_file}', fg=typer.colors.YELLOW)
                    return

        with open(rc_file, 'a', encoding='utf-8') as f:
            f.write(f'\n{marker}\n')
            f.write(script)
            f.write('\n')

        typer.secho(f'✓ Completion installed to {rc_file}', fg=typer.colors.GREEN, bold=True)
        typer.echo(f'  Restart your shell or run: source {rc_file}')


if __name__ == '__main__':
    app()
