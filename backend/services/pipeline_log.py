import logging

logger = logging.getLogger("pipeline")


def step_start(step: str, detail: str = "") -> None:
    if detail:
        logger.info("【%s】开始：%s", step, detail)
    else:
        logger.info("【%s】开始", step)


def step_pass(step: str, detail: str = "") -> None:
    if detail:
        logger.info("【%s】审核通过：%s", step, detail)
    else:
        logger.info("【%s】审核通过", step)


def step_fail(step: str, detail: str) -> None:
    logger.error("【%s】审核失败：%s", step, detail)
