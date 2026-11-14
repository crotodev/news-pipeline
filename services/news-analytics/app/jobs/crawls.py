"""Closed crawl contract atop durable jobs, never an in-process crawler."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator
from app.api.problems import Problem
from app.jobs.handlers import HandlerSpec,JobKind,RetryPolicy
from app.jobs.schedules import DailySchedule

Spider=Literal['cnn','foxnews','nbcnews','reuters','bbc','apnews','guardian','nytimes','washingtonpost','wsj','aljazeera','cbsnews']
SOURCES={'cnn':'cnn.com','foxnews':'foxnews.com','nbcnews':'nbcnews.com','reuters':'reuters.com','bbc':'bbc.com',
    'apnews':'apnews.com','guardian':'theguardian.com','nytimes':'nytimes.com','washingtonpost':'washingtonpost.com',
    'wsj':'wsj.com','aljazeera':'aljazeera.com','cbsnews':'cbsnews.com'}


class CrawlPayload(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    spider: Spider
    max_runtime_seconds: int=Field(default=300,ge=1,le=3600)
    max_requests: int=Field(default=1000,ge=1,le=10000)
    concurrency: int=Field(default=4,ge=1,le=16)
    depth_limit: int=Field(default=3,ge=1,le=10)
    download_timeout_seconds: int=Field(default=15,ge=1,le=60)


class CrawlSchedule(CrawlPayload,DailySchedule):
    # Launch cadence is distinct from SourceSchedule expected-delivery windows.
    model_config=ConfigDict(extra='forbid',strict=True)


def payload_from_schedule(spec):
    return CrawlPayload.model_validate({k:spec[k] for k in CrawlPayload.model_fields if k in spec},strict=True)


async def external_only(context,payload):
    raise Problem(503,'job_unsupported','Crawl execution requires the scoped scraper worker')


def crawl_handler(allowed_spiders):
    class ConfiguredCrawlPayload(CrawlPayload):
        @field_validator('spider')
        @classmethod
        def configured_source(cls,value):
            if value not in allowed_spiders:
                raise ValueError('Crawl worker unavailable for this source')
            return value
    return HandlerSpec(JobKind.CRAWL,ConfiguredCrawlPayload,external_only,RetryPolicy.OPERATOR_ONLY,1)
