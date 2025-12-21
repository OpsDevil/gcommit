"""Diagnostic checks for gcommit configuration and connectivity."""

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import typer
from openai import OpenAI

from gcommit.config import find_local_config


@dataclass
class CheckResult:
    """Result of a diagnostic check."""

    name: str
    passed: bool
    message: str
    hint: str | None = None


def check_git() -> CheckResult:
    """Check if git is available in PATH."""
    git_path = shutil.which('git')
    if git_path:
        try:
            result = subprocess.run(['git', '--version'], capture_output=True, text=True, check=False)
            version = result.stdout.strip() if result.returncode == 0 else 'unknown'
            return CheckResult('Git', True, f'{version} ({git_path})')
        except Exception:
            pass
    return CheckResult('Git', False, 'not found in PATH', 'Install git: https://git-scm.com/downloads')


def check_config() -> CheckResult:
    """Check configuration files."""
    xdg_config_home = os.getenv('XDG_CONFIG_HOME', str(Path.home() / '.config'))
    global_config = Path(xdg_config_home) / 'gcommit' / 'config.yaml'
    local_config = find_local_config()

    configs_found = []
    if global_config.exists():
        configs_found.append(f'global: {global_config}')
    if local_config:
        configs_found.append(f'local: {local_config}')

    if configs_found:
        return CheckResult('Config', True, ', '.join(configs_found))

    return CheckResult(
        'Config',
        False,
        'no config file found',
        f'Create config at {global_config} or run gcommit to generate default',
    )


def check_api_key() -> CheckResult:
    """Check if API key is configured."""
    api_key = os.getenv('OPENAI_API_KEY')
    source = 'env'

    if not api_key:
        # Try to load from config
        xdg_config_home = os.getenv('XDG_CONFIG_HOME', str(Path.home() / '.config'))
        global_config = Path(xdg_config_home) / 'gcommit' / 'config.yaml'
        local_config = find_local_config()

        import yaml

        for config_path, src in [(local_config, 'local config'), (global_config, 'global config')]:
            if config_path and config_path.exists():
                try:
                    with open(config_path, encoding='utf-8') as f:
                        config = yaml.safe_load(f) or {}
                    if key := config.get('llm', {}).get('api_key'):
                        api_key = key
                        source = src
                        break
                except Exception:
                    pass

    if not api_key:
        return CheckResult(
            'API Key',
            False,
            'not configured',
            "Set OPENAI_API_KEY env var or add 'api_key' to config",
        )

    if api_key == 'sk-your-key-here':
        return CheckResult(
            'API Key',
            False,
            'placeholder value detected',
            'Replace with your actual OpenAI API key',
        )

    # Mask the key for display
    if len(api_key) > 8:
        masked = f'{api_key[:3]}...{api_key[-4:]}'
    else:
        masked = '***'

    return CheckResult('API Key', True, f'{masked} (from {source})')


def check_base_url() -> CheckResult:
    """Check base URL configuration and reachability."""
    import urllib.request
    import urllib.error

    base_url = os.getenv('OPENAI_BASE_URL')
    source = 'env'

    if not base_url:
        # Try to load from config
        xdg_config_home = os.getenv('XDG_CONFIG_HOME', str(Path.home() / '.config'))
        global_config = Path(xdg_config_home) / 'gcommit' / 'config.yaml'
        local_config = find_local_config()

        import yaml

        for config_path, src in [(local_config, 'local config'), (global_config, 'global config')]:
            if config_path and config_path.exists():
                try:
                    with open(config_path, encoding='utf-8') as f:
                        config = yaml.safe_load(f) or {}
                    if url := config.get('llm', {}).get('base_url'):
                        base_url = url
                        source = src
                        break
                except Exception:
                    pass

    if not base_url:
        base_url = 'https://api.openai.com/v1'
        source = 'default'

    # Check if URL is reachable
    try:
        req = urllib.request.Request(base_url, method='HEAD')
        req.add_header('User-Agent', 'gcommit-doctor/1.0')
        with urllib.request.urlopen(req, timeout=5):
            pass
        return CheckResult('Base URL', True, f'{base_url} (from {source}, reachable)')
    except urllib.error.HTTPError as e:
        # 404/405 is fine - means server is reachable
        if e.code in (404, 405, 401, 403):
            return CheckResult('Base URL', True, f'{base_url} (from {source}, reachable)')
        return CheckResult(
            'Base URL',
            False,
            f'{base_url} (HTTP {e.code})',
            'Check if the URL is correct and the server is running',
        )
    except urllib.error.URLError as e:
        return CheckResult(
            'Base URL',
            False,
            f'{base_url} (unreachable: {e.reason})',
            'Check your internet connection or the base_url setting',
        )
    except Exception as e:
        return CheckResult('Base URL', False, f'{base_url} (error: {e})', 'Check the base_url configuration')


def check_api_auth(verbose: bool = False) -> CheckResult:
    """Check API authentication by listing models."""
    api_key = os.getenv('OPENAI_API_KEY')
    base_url = os.getenv('OPENAI_BASE_URL')

    if not api_key:
        # Try to load from config
        xdg_config_home = os.getenv('XDG_CONFIG_HOME', str(Path.home() / '.config'))
        global_config = Path(xdg_config_home) / 'gcommit' / 'config.yaml'
        local_config = find_local_config()

        import yaml

        for config_path in [local_config, global_config]:
            if config_path and config_path.exists():
                try:
                    with open(config_path, encoding='utf-8') as f:
                        config = yaml.safe_load(f) or {}
                    llm_config = config.get('llm', {})
                    if not api_key and (key := llm_config.get('api_key')):
                        api_key = key
                    if not base_url and (url := llm_config.get('base_url')):
                        base_url = url
                except Exception:
                    pass

    if not api_key or api_key == 'sk-your-key-here':
        return CheckResult('API Auth', False, 'skipped (no valid API key)', 'Configure a valid API key first')

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        models = client.models.list()
        model_count = len(list(models))
        return CheckResult('API Auth', True, f'valid ({model_count} models available)')
    except Exception as e:
        error_msg = str(e)
        if 'authentication' in error_msg.lower() or 'api key' in error_msg.lower():
            return CheckResult('API Auth', False, 'invalid API key', 'Check your API key is correct and active')
        if 'connection' in error_msg.lower():
            return CheckResult('API Auth', False, 'connection failed', 'Check your internet connection')
        return CheckResult('API Auth', False, f'error: {error_msg[:50]}', 'Check API configuration')


def run_doctor(verbose: bool = False) -> bool:
    """Run all diagnostic checks and display results."""
    typer.echo()
    typer.secho('gcommit doctor', fg=typer.colors.CYAN, bold=True)
    typer.secho('─' * 40, fg=typer.colors.CYAN)
    typer.echo()

    checks = [
        check_git(),
        check_config(),
        check_api_key(),
        check_base_url(),
        check_api_auth(verbose),
    ]

    all_passed = True
    hints = []

    for check in checks:
        if check.passed:
            typer.secho('✓ ', fg=typer.colors.GREEN, bold=True, nl=False)
            typer.secho(f'{check.name}: ', bold=True, nl=False)
            typer.echo(check.message)
        else:
            typer.secho('✗ ', fg=typer.colors.RED, bold=True, nl=False)
            typer.secho(f'{check.name}: ', bold=True, nl=False)
            typer.secho(check.message, fg=typer.colors.RED)
            all_passed = False
            if check.hint:
                hints.append((check.name, check.hint))

    typer.echo()

    if hints:
        typer.secho('Hints:', fg=typer.colors.YELLOW, bold=True)
        for name, hint in hints:
            typer.echo(f'  • {name}: {hint}')
        typer.echo()

    if all_passed:
        typer.secho('All checks passed!', fg=typer.colors.GREEN, bold=True)
    else:
        typer.secho('Some checks failed. See hints above.', fg=typer.colors.RED)

    typer.echo()
    return all_passed
