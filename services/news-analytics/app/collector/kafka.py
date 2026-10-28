"""Read-only Admin API snapshots, with one deadline and bounded partition counts."""
from dataclasses import dataclass
from datetime import datetime, timezone
import time
from confluent_kafka import TopicCollection, TopicPartition
from confluent_kafka.admin import AdminClient, OffsetSpec


@dataclass(frozen=True)
class BrokerPartition:
    topic: str
    partition: int
    generation: str
    topic_id: str | None
    earliest: int
    latest: int
    observed_at: datetime


def observed_topic_ids(admin, topics, timeout_s=2):
    deadline=time.monotonic()+timeout_s
    result={}
    try:
        futures=admin.describe_topics(TopicCollection(list(topics)), request_timeout=timeout_s)
        for name,future in futures.items():
            topic_id=str(future.result(max(.001,deadline-time.monotonic())).topic_id)
            if topic_id and topic_id!="AAAAAAAAAAAAAAAAAAAAAA": result[name]=topic_id
    except Exception:
        pass
    return result


class KafkaOffsets:
    def __init__(self, bootstrap_servers, generation, *, timeout_s=3, max_partitions=256):
        if not .01 <= timeout_s <= 30 or not 1 <= max_partitions <= 256:
            raise ValueError("invalid_kafka_probe_bounds")
        self.admin=AdminClient({"bootstrap.servers":bootstrap_servers,"socket.timeout.ms":max(100,int(timeout_s*1000))})
        self.generation,self.timeout_s,self.max_partitions=generation,timeout_s,max_partitions

    def snapshot(self, topics):
        if not 1 <= len(topics) <= 32: raise ValueError("invalid_topic_budget")
        deadline=time.monotonic()+self.timeout_s
        def remaining():
            value=deadline-time.monotonic()
            if value<=0: raise TimeoutError("kafka_probe_timeout")
            return value
        descriptions=self.admin.describe_topics(TopicCollection(list(topics)),request_timeout=remaining())
        partitions=[]
        for topic,future in descriptions.items():
            description=future.result(remaining())
            identity=str(description.topic_id)
            identity=None if identity=="AAAAAAAAAAAAAAAAAAAAAA" else identity
            for partition in description.partitions:
                partitions.append((TopicPartition(topic,partition.id),identity))
                if len(partitions)>self.max_partitions: raise ValueError("partition_budget_exceeded")
        earliest=self.admin.list_offsets({part:OffsetSpec.earliest() for part,_ in partitions},request_timeout=remaining())
        latest=self.admin.list_offsets({part:OffsetSpec.latest() for part,_ in partitions},request_timeout=remaining())
        rows=[]
        for part,identity in partitions:
            low=earliest[part].result(remaining()).offset
            high=latest[part].result(remaining()).offset
            if low<0 or high<low: raise ValueError("invalid_broker_bounds")
            rows.append(BrokerPartition(part.topic,part.partition,self.generation,identity,low,high,datetime.now(timezone.utc)))
        return rows
