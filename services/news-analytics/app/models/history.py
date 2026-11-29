"""Typed binding for the Task23 retained aggregate schema."""
from sqlalchemy import Table,Column,Text,DateTime
from sqlalchemy.dialects.postgresql import JSONB
from app.models.articles import metadata,timestamps
analytics_rollups=Table('analytics_rollups',metadata,
    *[Column(name,Text,primary_key=True) for name in ('definition_version','grain','time_basis')],
    Column('time_bucket',DateTime(timezone=True),primary_key=True),
    Column('dimension_key',Text,primary_key=True),Column('model_version_id',Text,primary_key=True),
    Column('window_end',DateTime(timezone=True)),Column('counts',JSONB),Column('sums',JSONB),
    Column('coverage',JSONB),Column('source_watermark',Text),*timestamps())
