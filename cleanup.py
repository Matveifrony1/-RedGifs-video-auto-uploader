"""Скрипт для удаления успешно загруженных видео"""

import os
from pathlib import Path
from datetime import datetime


def find_latest_results_file() -> Path | None:
    """
    Найти последний файл с результатами

    Returns:
        Path к последнему файлу результатов или None
    """
    current_dir = Path.cwd()
    results_files = list(current_dir.glob("results_*.txt"))

    if not results_files:
        return None

    # Сортируем по времени изменения (самый свежий последний)
    results_files.sort(key=lambda f: f.stat().st_mtime)
    return results_files[-1]


def parse_results_file(filepath: Path) -> dict:
    """
    Парсинг файла результатов

    Args:
        filepath: Путь к файлу результатов

    Returns:
        Словарь с успешными, провальными и пропущенными файлами
    """
    results = {
        "success": [],
        "failed": [],
        "skipped": []
    }

    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()

            # Пропускаем комментарии и пустые строки
            if not line or line.startswith('#'):
                continue

            # Парсим формат: STATUS|FILENAME|URL_OR_ERROR
            parts = line.split('|', 2)
            if len(parts) != 3:
                continue

            status, filename, info = parts

            if status == "SUCCESS":
                results["success"].append({"filename": filename, "url": info})
            elif status == "FAILED":
                results["failed"].append({"filename": filename, "error": info})
            elif status == "SKIPPED":
                results["skipped"].append({"filename": filename, "reason": info})

    return results


def delete_successful_videos(success_list: list, videos_dir: Path) -> dict:
    """
    Удаление успешно загруженных видео

    Args:
        success_list: Список успешных загрузок
        videos_dir: Папка с видео

    Returns:
        Статистика удаления
    """
    stats = {
        "deleted": [],
        "not_found": [],
        "errors": []
    }

    for item in success_list:
        filename = item["filename"]
        filepath = videos_dir / filename

        try:
            if filepath.exists():
                filepath.unlink()
                stats["deleted"].append(filename)
                print(f"✓ Удалено: {filename}")
            else:
                stats["not_found"].append(filename)
                print(f"⚠ Не найдено: {filename}")
        except Exception as e:
            stats["errors"].append({"filename": filename, "error": str(e)})
            print(f"✗ Ошибка при удалении {filename}: {e}")

    return stats


def main():
    """Главная функция"""
    print("\n" + "=" * 60)
    print("Cleanup - Удаление успешно загруженных видео")
    print("=" * 60)

    # Поиск последнего файла результатов
    results_file = find_latest_results_file()

    if not results_file:
        print("✗ Файлы с результатами не найдены!")
        print("Запусти main.py хотя бы один раз для создания файла результатов.")
        input("\nEnter для выхода...")
        return

    print(f"\nНайден файл: {results_file.name}")
    file_time = datetime.fromtimestamp(results_file.stat().st_mtime)
    print(f"Создан: {file_time.strftime('%Y-%m-%d %H:%M:%S')}")

    # Парсинг результатов
    results = parse_results_file(results_file)

    total_success = len(results["success"])
    total_failed = len(results["failed"])
    total_skipped = len(results["skipped"])

    print("\n" + "=" * 60)
    print("Статистика из файла результатов:")
    print("=" * 60)
    print(f"✓ Успешно загружено: {total_success}")
    print(f"✗ Ошибки загрузки:    {total_failed}")
    print(f"⊘ Пропущено:         {total_skipped}")
    print("=" * 60)

    if total_success == 0:
        print("\n✓ Нет успешно загруженных видео для удаления.")
        input("\nEnter для выхода...")
        return

    # Подтверждение удаления
    print(f"\n⚠ Будет удалено {total_success} файлов из папки 'videos/'")
    confirm = input("Продолжить? (y/N): ").strip().lower()

    if confirm != 'y':
        print("Отменено пользователем.")
        input("\nEnter для выхода...")
        return

    # Удаление файлов
    videos_dir = Path.cwd() / "videos"
    if not videos_dir.exists():
        print(f"\n✗ Папка 'videos' не найдена!")
        input("\nEnter для выхода...")
        return

    print("\n" + "=" * 60)
    print("Удаление файлов:")
    print("=" * 60)

    stats = delete_successful_videos(results["success"], videos_dir)

    # Итоговая статистика
    print("\n" + "=" * 60)
    print("Итоги удаления:")
    print("=" * 60)
    print(f"✓ Удалено:    {len(stats['deleted'])}")
    print(f"⚠ Не найдено: {len(stats['not_found'])}")
    print(f"✗ Ошибки:     {len(stats['errors'])}")
    print("=" * 60)

    # Детали
    if stats["deleted"]:
        print("\nУдалённые файлы:")
        for filename in stats["deleted"]:
            print(f"  - {filename}")

    if stats["not_found"]:
        print("\nНе найденные файлы:")
        for filename in stats["not_found"]:
            print(f"  - {filename}")

    if stats["errors"]:
        print("\nОшибки:")
        for item in stats["errors"]:
            print(f"  - {item['filename']}: {item['error']}")

    print("\n" + "=" * 60)
    input("\nEnter для выхода...")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nПрервано пользователем")
    except Exception as e:
        print(f"\n✗ Критическая ошибка: {e}")
        input("\nEnter для выхода...")
