import json
import os
import re
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile


KNOWLEDGE = '02 知识库'
INDEX = '索引.md'
LOG = '更新日志.md'
NOTE_MARKER = 'agent_system: dual-agent'
SOURCE_LIMIT = 32_000
LIBRARY_FOLDERS = ('01 原始资料', KNOWLEDGE, '维基')


def note_name(title: str) -> str:
    title = title.strip()
    if (not title or len(title) > 80 or title in {'索引', '更新日志'}
            or title.startswith('.') or title.endswith('.')
            or re.search(r'[<>:"/\\|?*#\[\]^\x00-\x1f]', title)
            or re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?', title, re.I)):
        raise ValueError('请用 --title 指定一个合法的笔记标题（1–80 字符，无扩展名）。')
    return title + '.md'


def atomic_write(path: Path, text: str) -> None:
    with NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(text.encode('utf-8'))
            stream.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def read_text(path: Path) -> str:
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return stream.read()


def with_entry(text: str, entry: str) -> str:
    newline = '\r\n' if '\r\n' in text else '\n'
    return text.rstrip('\r\n') + newline * 2 + entry.replace('\n', newline) + newline


def frontmatter(text: str) -> list[str]:
    lines = text.splitlines()
    if not lines or lines[0] != '---':
        return []
    try:
        return lines[1:lines.index('---', 1)]
    except ValueError:
        return []


def summary_of(text: str) -> str:
    for line in frontmatter(text):
        if line.startswith('agent_summary: '):
            try:
                value = json.loads(line.removeprefix('agent_summary: '))
                if isinstance(value, str) and value.strip():
                    return ' '.join(value.split())[:180]
            except ValueError:
                break
    return 'GPT 审核汇总的协同成果。'


def is_agent_note(text: str) -> bool:
    return bool({NOTE_MARKER, 'agent_system: three-model'} & set(frontmatter(text)))


class Vault:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.knowledge = self.checked(KNOWLEDGE)
        if not (self.root / '.obsidian').is_dir() or not self.knowledge.is_dir():
            raise ValueError('找不到 Obsidian 知识库，请在 .env 中检查 OBSIDIAN_VAULT。')

    def checked(self, relative: Path | str) -> Path:
        path = self.root / relative
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root) or resolved != path:
            raise ValueError('请指定库内的实际路径。')
        return path

    def sources(self, inputs: list[str]) -> dict[str, str]:
        sources = {}
        remaining = SOURCE_LIMIT
        for name in inputs:
            relative = Path(name)
            if (relative.is_absolute() or len(relative.parts) < 2 or relative.parts[0] not in LIBRARY_FOLDERS
                    or relative.suffix.lower() != '.md' or any(part.startswith('.') for part in relative.parts)
                    or re.search(r'[#\[\]|^]', relative.as_posix())):
                raise ValueError('资料须是「01 原始资料」「02 知识库」或「维基」内的 Markdown 相对路径。')
            path = self.checked(relative)
            with path.open(encoding='utf-8-sig') as stream:
                content = stream.read(remaining + 1)
            if len(content) > remaining:
                raise ValueError(f'选中的资料合计超过 {SOURCE_LIMIT} 字符，请减少资料。')
            remaining -= len(content)
            sources[relative.as_posix()] = content
        return sources

    def find(self, query: str) -> list[str]:
        matches = []
        for folder in LIBRARY_FOLDERS:
            for path in self.checked(folder).rglob('*.md'):
                relative = path.relative_to(self.root)
                if (path.resolve() == path and not any(part.startswith('.') for part in relative.parts)
                        and query.casefold() in path.stem.casefold()):
                    matches.append(relative.as_posix())
        return sorted(matches)

    @contextmanager
    def write_lock(self):
        lock = self.root / '.three-model-agent.lock'
        try:
            lock.mkdir()
        except FileExistsError:
            raise ValueError('有另一个 Agent 正在入库。若应用已经关闭，请移除空目录 .three-model-agent.lock。') from None
        try:
            yield
        finally:
            lock.rmdir()

    def save(self, title: str, text: str, *, restore: bool = False) -> Path:
        if not is_agent_note(text):
            raise ValueError('该文件缺少协同成果标记。')
        filename = note_name(title)
        note = self.checked(Path(KNOWLEDGE) / filename)
        index = self.checked(Path(KNOWLEDGE) / INDEX)
        log = self.checked(Path(KNOWLEDGE) / LOG)
        link = f'[[{KNOWLEDGE}/{title}]]'
        with self.write_lock():
            exists = note.exists()
            if exists and (not restore or read_text(note).splitlines() != text.splitlines()):
                raise ValueError(f'笔记已存在，请检查 {note.name} 或改用其他标题。')
            index_text = read_text(index) if index.exists() else '# 知识索引\n'
            log_text = read_text(log) if log.exists() else '# 更新日志\n'
            links = (link, f'[[{KNOWLEDGE}/{title}|')
            if not exists:
                atomic_write(note, text)
            try:
                if not any(item in index_text for item in links):
                    heading = re.search(r'(?m)^## Agent 协同\r?$', index_text)
                    if heading is None:
                        index_text = with_entry(index_text, '## Agent 协同')
                    entry = f'- {link}：{summary_of(text)}'
                    heading = re.search(r'(?m)^## Agent 协同\r?$', index_text)
                    next_heading = re.search(r'(?m)^## ', index_text[heading.end():]) if heading else None
                    if next_heading:
                        start = heading.end() + next_heading.start()
                        newline = '\r\n' if '\r\n' in index_text else '\n'
                        index_text = with_entry(index_text[:start], entry) + newline + index_text[start:]
                    else:
                        index_text = with_entry(index_text, entry)
                    atomic_write(index, index_text)
                if not any(item in log_text for item in links):
                    action = '恢复' if restore else '归档'
                    atomic_write(log, with_entry(log_text, f'- {date.today()}｜{action}Agent 协同成果 {link}。'))
            except OSError as error:
                raise ValueError(f'成果已保存在 {note}，索引或日志更新失败。请用 repair "{title}" 补齐。') from error
        return note


def render_note(title: str, summary: str, markdown: str, sources: dict[str, str],
                models: dict[str, str], *, demo: bool = False) -> str:
    note_name(title)
    source_links = '\n'.join(f'- [[{name[:-3]}]]' for name in sources)
    source_links = source_links or '本次任务未引用库内笔记。'
    model_labels = '、'.join(f'{provider}（{model}）' for provider, model in models.items())
    demo_property = 'agent_mode: offline-demo\n' if demo else ''
    metadata = (
        f'---\ntitle: {json.dumps(title, ensure_ascii=False)}\ndate: {date.today()}\n'
        f'{NOTE_MARKER}\n{demo_property}agent_summary: {json.dumps(summary, ensure_ascii=False)}\ntags:\n  - AI协同\n---'
    )
    notice = '> [!NOTE]\n> 本页来自离线演示。\n\n' if demo else ''
    return (f'{metadata}\n\n# {title}\n\n{notice}{markdown.strip()}\n\n## 库内来源\n\n'
            f'{source_links}\n\n## 参与模型\n\n{model_labels}\n')
