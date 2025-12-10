"""Главный файл - точка входа в приложение"""

import asyncio
import random
from pathlib import Path

import aiohttp

from src import __version__
from src.config import Config
from src.api_client import RedGifsAPIClient
from src.uploader import VideoUploader
from src.utils import find_video_files, format_time, check_ffprobe_installed
from src.logger import setup_logger
from src.results_saver import ResultsSaver

logger = setup_logger()


async def delayed_upload(
    uploader: VideoUploader,
    session: aiohttp.ClientSession,
    filepath: str,
    index: int,
    total: int,
    delay: float
):
    """
    Загрузка с задержкой для избежания rate limit

    Args:
        uploader: Экземпляр VideoUploader
        session: aiohttp сессия
        filepath: Путь к файлу
        index: Номер файла
        total: Всего файлов
        delay: Задержка перед стартом в секундах
    """
    # Проверка rate limit перед стартом
    if uploader.rate_limit.reached:
        filename = Path(filepath).name
        logger.warning(f"[Поток {index}] {filename} - пропущено (лимит достигнут)")
        return filename, "✗ ПРОПУЩЕНО (лимит достигнут)"

    if delay > 0:
        logger.info(f"[Поток {index}] Старт через {delay:.1f} сек...")
        await asyncio.sleep(delay)

        # Проверка rate limit после задержки
        if uploader.rate_limit.reached:
            filename = Path(filepath).name
            logger.warning(f"[Поток {index}] {filename} - пропущено (лимит достигнут)")
            return filename, "✗ ПРОПУЩЕНО (лимит достигнут)"

    return await uploader.upload_video(session, filepath, index, total)


async def main():
    """Главная функция приложения"""
    try:
        # Загрузка конфигурации
        config = Config()
    except ValueError as e:
        logger.error(str(e))
        input("Нажми Enter для выхода...")
        return

    # Проверка ffprobe
    if not check_ffprobe_installed():
        logger.error("=" * 60)
        logger.error("ffprobe НЕ УСТАНОВЛЕН!")
        logger.error("=" * 60)
        logger.error("ffprobe необходим для определения длительности видео.")
        logger.error("")
        logger.error("Установи FFmpeg одним из способов:")
        logger.error("  1. winget install FFmpeg")
        logger.error("  2. choco install ffmpeg")
        logger.error("  3. Скачай с https://ffmpeg.org/download.html")
        logger.error("=" * 60)
        input("Нажми Enter для выхода...")
        return

    # Поиск видео файлов в папке videos
    videos_dir = Path(__file__).parent / "videos"
    if not videos_dir.exists():
        logger.error("Папка 'videos' не найдена! Создай папку videos и положи туда видео.")
        input("Нажми Enter для выхода...")
        return

    video_files = find_video_files(videos_dir)

    if not video_files:
        logger.warning("Видео файлы не найдены в папке 'videos'")
        input("Enter для выхода...")
        return

    # Заголовок
    print("\n" + "=" * 60)
    print(f"RedGifs Uploader v{__version__}")
    print("=" * 60)
    logger.info(f"Файлов: {len(video_files)}")
    logger.info(f"Потоков: {config.threads}")
    logger.info(f"Теги: {', '.join(config.tags)}")
    logger.info(f"Токен: {config.bearer_token[:20]}...{config.bearer_token[-10:]}")
    if config.proxy_url:
        logger.info("Прокси: ✓")
    print("=" * 60)

    # Создание клиентов
    api_client = RedGifsAPIClient(config)
    uploader = VideoUploader(config, api_client)

    # Асинхронная загрузка
    connector = aiohttp.TCPConnector(limit=config.threads * 2)
    async with aiohttp.ClientSession(connector=connector) as session:

        # Создание задач с задержками
        tasks = []
        for i, video_file in enumerate(video_files, 1):
            delay = random.uniform(10, 20) if i > 1 else 0
            task = delayed_upload(uploader, session, str(video_file), i, len(video_files), delay)
            tasks.append(task)

        # Семафор для ограничения параллельных загрузок
        semaphore = asyncio.Semaphore(config.threads)

        async def limited_upload(task):
            async with semaphore:
                return await task

        limited_tasks = [limited_upload(task) for task in tasks]
        results = await asyncio.gather(*limited_tasks, return_exceptions=True)

    # Подсчет результатов
    success = sum(1 for r in results if isinstance(r, tuple) and r[1].startswith("✓"))
    skipped = sum(1 for r in results if isinstance(r, tuple) and "ПРОПУЩЕНО" in r[1])
    failed = sum(1 for r in results if isinstance(r, tuple) and r[1].startswith("✗") and "ПРОПУЩЕНО" not in r[1])

    # Итоговая статистика
    print("\n" + "=" * 60)
    print("ИТОГИ:")
    print("=" * 60)
    logger.info(f"✓ Успешно: {success}")
    if failed > 0:
        logger.error(f"✗ Ошибки: {failed}")
    if skipped > 0:
        logger.warning(f"⊘ Пропущено (лимит): {skipped}")
    logger.info(f"Всего: {len(video_files)}")

    # Сообщение о лимите
    if uploader.rate_limit.reached and uploader.rate_limit.delay > 0:
        print("=" * 60)
        logger.warning("⚠ ЛИМИТ ГИФОК ДОСТИГНУТ")
        print("=" * 60)
        logger.warning(f"Можно загрузить больше через: {format_time(uploader.rate_limit.delay)}")
        print("=" * 60)

    # Детальная информация
    print("=" * 60)
    print("Детали:")
    print("=" * 60)
    for result in results:
        if isinstance(result, tuple):
            filename, status = result
            if status.startswith("✓"):
                logger.info(f"{filename}: {status}")
            elif "ПРОПУЩЕНО" in status:
                logger.warning(f"{filename}: {status}")
            else:
                logger.error(f"{filename}: {status}")
        else:
            logger.error(f"Исключение: {result}")
    print("=" * 60)

    # Сохранение результатов в файл
    try:
        results_file = ResultsSaver.save_results(results)
        logger.info(f"Результаты сохранены: {results_file}")
    except Exception as e:
        logger.error(f"Не удалось сохранить результаты: {e}")

    input("\nEnter для выхода...")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning("\nПрервано пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}", exc_info=True)
        input("Enter для выхода...")
