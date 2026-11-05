"""Catalog and selected immutable reviewed samples over retained evidence."""
from collections import Counter
from datetime import datetime, timezone
from sqlalchemy import select,func,case,and_,or_
from app.api.problems import Problem
from app.models.operations import model_versions,training_runs,review_label_history as history
from app.models.articles import inference_results as results
from app.queries.articles import filtered_rows
from app.schemas.queries import ArticleFilters
from app.domain.drift import compare_distributions,CONFIDENCE_EDGES


def model_item(row):
    meta=row['metadata'] or {}
    return dict(id=row['id'],kind=row['kind'],artifact_hash=row['artifact_hash'],labels=row['labels'],version_state='known',role=meta.get('role','unspecified'),source=meta.get('source','operational_event' if meta.get('model_name') else 'legacy_registry'),training_link_state=meta.get('training_link_state','unknown'),training_run_id=meta.get('training_run_id'),**{k:meta.get(k) for k in ('tokenizer_version','config_version','preprocessing_version')})


def unknown_item(id,kind):
    return dict(id=id,kind=kind,artifact_hash=None,labels=[],version_state='legacy_unknown' if id=='legacy:'+kind else 'unregistered',role='historical_inference',source='inference_result',training_link_state='unknown')


async def get_model(session,id):
    row=(await session.execute(select(model_versions).where(model_versions.c.id==id))).mappings().one_or_none()
    if row:return model_item(row)
    for kind in ('topic','sentiment'):
        version=results.c.model_version_ids[kind].as_string()
        predicate=version.is_(None) if id=='legacy:'+kind else version==id
        if await session.scalar(select(results.c.id).where(predicate).limit(1)):
            return unknown_item(id,kind)
    raise Problem(404,'model_missing','Model version was not found in retained evidence')


async def catalog(session):
    rows=(await session.execute(select(model_versions).order_by(model_versions.c.id).limit(101))).mappings().all()
    items=[model_item(r) for r in rows[:100]];seen={r['id'] for r in items};truncated=len(rows)>100
    for kind in ('topic','sentiment'):
        version=results.c.model_version_ids[kind].as_string()
        values=(await session.scalars(select(version).distinct().order_by(version).limit(101))).all()
        truncated=truncated or len(values)>100
        for value in values[:100]:
            id=value or 'legacy:'+kind
            if id not in seen:items.append(unknown_item(id,kind));seen.add(id)
    return dict(items=items[:100],truncated=truncated or len(items)>100)


async def training_history(session):
    rows=(await session.execute(select(training_runs).order_by(training_runs.c.created_at.desc(),training_runs.c.id).limit(101))).mappings().all()
    return dict(items=[{k:r[k] for k in ('id','model_version_id','dataset','parameters','metrics','series','provenance')} for r in rows[:100]],truncated=len(rows)>100)


async def detail(session,id):
    item=await get_model(session,id)
    kind=item['kind'];dimension='category' if kind=='topic' else 'sentiment'
    actual=history.c.sample_provenance['model_version_ids'][kind].as_string()
    rows=(await session.execute(select(history).where(history.c.dimension==dimension,actual.is_(None) if id=='legacy:'+kind else actual==id).order_by(history.c.reviewed_at.desc(),history.c.review_label_id,history.c.version.desc()).limit(101))).mappings().all()
    choices=[dict(review_id=r['review_label_id'],version=r['version'],revision_id=r['revision_id'],result_id=r['sample_provenance'].get('result_id'),label=r['label'],dimension=r['dimension'],reviewed_at=r['reviewed_at']) for r in rows[:100]]
    return dict(item=item,review_choices=choices,reviews_truncated=len(rows)>100)


async def drift(session,id,filters,now):
    item=await get_model(session,id)
    window=filters.window(now);duration=window[1]-window[0]
    current=ArticleFilters.model_validate({**filters.model_dump(by_alias=True),'from':window[0],'to':window[1]})
    baseline=ArticleFilters.model_validate({**filters.model_dump(by_alias=True),'from':window[0]-duration,'to':window[0]})
    labels=item['labels'];kind=item['kind'];field='category' if kind=='topic' else 'sentiment'
    async def distribution(f):
        rows=filtered_rows(f,f.window(now)).subquery()
        predicate=rows.c.model_version_ids[kind].as_string()==id
        label=rows.c[field+'_label'];score=rows.c[field+'_score']
        label_counts=dict((await session.execute(select(label,func.count()).where(predicate).select_from(rows).group_by(label))).all())
        bucket=case((score==1,9),else_=func.floor(score*10))
        bins=dict((await session.execute(select(bucket,func.count()).where(predicate,score>=0,score<=1).select_from(rows).group_by(bucket))).all())
        total=sum(label_counts.values())
        counts=[label_counts.get(k,0) for k in labels]
        confidence=[bins.get(i,0) for i in range(10)]
        return total,counts,confidence,total-sum(counts),total-sum(confidence),any(k is not None and k not in labels for k in label_counts)
    a,b=await distribution(current),await distribution(baseline)
    category=compare_distributions(a[1],b[1],labels,labels)
    bins=[str(v) for v in CONFIDENCE_EDGES[:-1]]
    confidence=compare_distributions(a[2],b[2],bins,bins)
    reason=None
    if item['version_state']!='known' or item['role']!='serving':reason='serving_identity_unavailable'
    elif not labels:reason='label_vocabulary_unavailable'
    elif a[5] or b[5]:reason='vocabulary_mismatch'
    if reason:
        category.update(state='unavailable',reason=reason,divergence=None)
        confidence.update(state='unavailable',reason=reason,divergence=None)
    category.update(current_counts=a[1],baseline_counts=b[1])
    confidence.update(current_counts=a[2],baseline_counts=b[2])
    return dict(model_version_id=id,kind=kind,filters=current,baseline_filters=baseline,comparison_policy='same_model_previous_equal_window',labels=labels,bins=list(CONFIDENCE_EDGES),bin_boundaries='lower_inclusive_upper_exclusive_last_inclusive',category=category,confidence=confidence,current_rows=a[0],baseline_rows=b[0],excluded_labels=[a[3],b[3]],excluded_confidence=[a[4],b[4]])


async def evaluation(session,id,selection):
    item=await get_model(session,id)
    if item['kind'] not in ('topic','sentiment'):raise Problem(422,'evaluation_kind','Unsupported reviewed dimension')
    kind=item['kind'];dimension='category' if kind=='topic' else 'sentiment'
    actual_model=None if id=='legacy:'+kind else id
    keys={(s.review_id,s.version) for s in selection}
    if len(keys)!=len(selection):raise Problem(422,'evaluation_selection','Duplicate review version selection')
    rows=(await session.execute(select(history).where(or_(*[and_(history.c.review_label_id==rid,history.c.version==v) for rid,v in keys])))).mappings().all()
    if len(rows)!=len(keys):raise Problem(422,'evaluation_selection','Selected review version is unavailable')
    result_ids={r['sample_provenance'].get('result_id') for r in rows}
    predictions={r['id']:r for r in (await session.execute(select(results).where(results.c.id.in_([r for r in result_ids if r])))).mappings().all()}
    selected=[];excluded=[];seen=set();matrix=Counter()
    for review in sorted(rows,key=lambda r:(r['review_label_id'],r['version'])):
        provenance=review['sample_provenance'];result_id=provenance.get('result_id');prediction=predictions.get(result_id)
        identity=dict(review_id=review['review_label_id'],version=review['version'])
        evidence=provenance.get('displayed_evidence') or {}
        reason=None
        if review['dimension']!=dimension or (provenance.get('model_version_ids') or {}).get(kind)!=actual_model:reason='model_context_mismatch'
        elif review['model_version_id'] not in (None,actual_model):reason='registry_context_mismatch'
        elif not prediction:reason='prediction_unavailable'
        elif prediction['revision_id']!=review['revision_id'] or provenance.get('revision_id')!=review['revision_id'] or (prediction['model_version_ids'] or {})!=provenance.get('model_version_ids'):reason='prediction_context_mismatch'
        elif provenance.get('displayed_evidence_status')!='matched_at_review_time' or evidence!={'revision_id':review['revision_id'],'result_id':result_id,'model_version_ids':prediction['model_version_ids']}:reason='displayed_evidence_unverified'
        elif provenance.get('selection_policy')!='client_selected_no_probability_claim':reason='selection_provenance_unavailable'
        elif item['labels'] and (review['label'] not in item['labels'] or prediction[dimension+'_label'] not in item['labels']):reason='vocabulary_mismatch'
        elif prediction[dimension+'_label'] is None:reason='prediction_label_unavailable'
        if reason:excluded.append({**identity,'reason':reason});continue
        if result_id in seen:raise Problem(422,'evaluation_selection','Select one review version per immutable prediction')
        seen.add(result_id)
        actual=review['label'];predicted=prediction[dimension+'_label']
        selected.append({**identity,'revision_id':review['revision_id'],'result_id':result_id,'actual':actual,'predicted':predicted,'sample_provenance':provenance})
        matrix[(actual,predicted)]+=1
    count=len(selected)
    return dict(model_version_id=id,dimension=dimension,selection=selection,selection_policy='client_selected_no_probability_claim',evidence_policy='immutable_review_version_exact_prediction_context',sample_count=count,accuracy=sum(v for (a,p),v in matrix.items() if a==p)/count if count else None,matrix=[dict(actual=a,predicted=p,count=n) for (a,p),n in sorted(matrix.items())],selected=selected,excluded=excluded)
