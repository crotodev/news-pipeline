export interface paths {
    "/api/v1/alert-rules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Alert Rules */
        get: operations["list_alert_rules_api_v1_alert_rules_get"];
        put?: never;
        /** Create Alert Rule */
        post: operations["create_alert_rule_api_v1_alert_rules_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/alert-rules/catalog": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Alert Catalog */
        get: operations["alert_catalog_api_v1_alert_rules_catalog_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/alert-rules/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview Alert Rule */
        post: operations["preview_alert_rule_api_v1_alert_rules_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/alert-rules/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Alert Rule */
        get: operations["read_alert_rule_api_v1_alert_rules__id__get"];
        /** Edit Alert Rule */
        put: operations["edit_alert_rule_api_v1_alert_rules__id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analytics/catalog": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Catalog */
        get: operations["get_catalog_api_v1_analytics_catalog_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analytics/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Query */
        post: operations["query_api_v1_analytics_query_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Annotations */
        get: operations["annotations_api_v1_annotations_get"];
        put?: never;
        /** Create Annotation */
        post: operations["create_annotation_api_v1_annotations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/annotations/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Annotation */
        get: operations["annotation_api_v1_annotations__id__get"];
        /** Edit Annotation */
        put: operations["edit_annotation_api_v1_annotations__id__put"];
        post?: never;
        /** Delete Annotation */
        delete: operations["delete_annotation_api_v1_annotations__id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/articles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Articles */
        get: operations["articles_api_v1_articles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/articles/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Detail */
        get: operations["detail_api_v1_articles__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/articles/{id}/lineage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lineage */
        get: operations["lineage_api_v1_articles__id__lineage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/articles/{id}/revisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Revisions */
        get: operations["revisions_api_v1_articles__id__revisions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/artifacts/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Artifact Info */
        get: operations["artifact_info_api_v1_artifacts__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/artifacts/{id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Download Artifact */
        get: operations["download_artifact_api_v1_artifacts__id__download_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Audit Page */
        get: operations["audit_page_api_v1_audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Login */
        post: operations["login_api_v1_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout */
        post: operations["logout_api_v1_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oidc/callback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Finish Oidc */
        get: operations["finish_oidc_api_v1_auth_oidc_callback_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/oidc/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Start Oidc */
        get: operations["start_oidc_api_v1_auth_oidc_start_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/batches/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Batch */
        get: operations["batch_api_v1_batches__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Capabilities */
        get: operations["capabilities_api_v1_capabilities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/dashboards": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Dashboards */
        get: operations["dashboards_api_v1_dashboards_get"];
        put?: never;
        /** Create Dashboard */
        post: operations["create_dashboard_api_v1_dashboards_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/dashboards/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Dashboard */
        get: operations["dashboard_api_v1_dashboards__id__get"];
        /** Edit Dashboard */
        put: operations["edit_dashboard_api_v1_dashboards__id__put"];
        post?: never;
        /** Delete Dashboard */
        delete: operations["delete_dashboard_api_v1_dashboards__id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/dashboards/{id}/clone": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Clone */
        post: operations["clone_api_v1_dashboards__id__clone_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/dashboards/{id}/publish": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Publish */
        post: operations["publish_api_v1_dashboards__id__publish_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/dashboards/{id}/revisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** History */
        get: operations["history_api_v1_dashboards__id__revisions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Events */
        get: operations["events_api_v1_events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Export */
        post: operations["create_export_api_v1_exports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/imports/catalog": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Catalog */
        get: operations["catalog_api_v1_imports_catalog_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/imports/coverage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Import Coverage */
        get: operations["import_coverage_api_v1_imports_coverage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/incidents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Incidents */
        get: operations["list_incidents_api_v1_incidents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/incidents/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Incident */
        get: operations["read_incident_api_v1_incidents__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/incidents/{id}/ack": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Acknowledge Incident */
        post: operations["acknowledge_incident_api_v1_incidents__id__ack_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/incidents/{id}/deliveries": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Incident Deliveries */
        get: operations["incident_deliveries_api_v1_incidents__id__deliveries_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/incidents/{id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Incident Timeline */
        get: operations["incident_timeline_api_v1_incidents__id__events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/incidents/{id}/notes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Add Incident Note */
        post: operations["add_incident_note_api_v1_incidents__id__notes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Jobs */
        get: operations["list_jobs_api_v1_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Job */
        get: operations["read_job_api_v1_jobs__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{id}/activity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Activity */
        get: operations["activity_api_v1_jobs__id__activity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Job */
        post: operations["cancel_job_api_v1_jobs__id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Retry Job */
        post: operations["retry_job_api_v1_jobs__id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Me */
        get: operations["me_api_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Catalog */
        get: operations["catalog_api_v1_models_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Detail */
        get: operations["detail_api_v1_models__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models/{id}/drift": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Drift */
        get: operations["drift_api_v1_models__id__drift_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models/{id}/evaluation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Evaluation */
        get: operations["evaluation_api_v1_models__id__evaluation_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/crawls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Crawls */
        get: operations["list_crawls_api_v1_operations_crawls_get"];
        put?: never;
        /** Create Crawl */
        post: operations["create_crawl_api_v1_operations_crawls_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/crawls/capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Capabilities */
        get: operations["capabilities_api_v1_operations_crawls_capabilities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/crawls/interrupted": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Interrupted Crawls */
        get: operations["interrupted_crawls_api_v1_operations_crawls_interrupted_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/crawls/schedules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Schedules */
        get: operations["list_schedules_api_v1_operations_crawls_schedules_get"];
        put?: never;
        /** Create Schedule */
        post: operations["create_schedule_api_v1_operations_crawls_schedules_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/crawls/schedules/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Pause Schedule */
        patch: operations["pause_schedule_api_v1_operations_crawls_schedules__id__patch"];
        trace?: never;
    };
    "/api/v1/operations/crawls/{id}/resolve-interrupted": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resolve Interrupted */
        post: operations["resolve_interrupted_api_v1_operations_crawls__id__resolve_interrupted_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/imports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Import */
        post: operations["create_import_api_v1_operations_imports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/metrics/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Metrics */
        get: operations["metrics_api_v1_operations_metrics__name__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/replay-preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview */
        post: operations["preview_api_v1_operations_replay_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/replays": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create */
        post: operations["create_api_v1_operations_replays_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/replays/{id}/items": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Outcomes */
        get: operations["outcomes_api_v1_operations_replays__id__items_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/operations/retention": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Retention */
        post: operations["create_retention_api_v1_operations_retention_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/overview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Overview */
        get: operations["overview_api_v1_overview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quality": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Quality */
        get: operations["quality_api_v1_quality_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quality/quarantine/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Quarantine */
        get: operations["quarantine_api_v1_quality_quarantine__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Reports */
        get: operations["list_reports_api_v1_reports_get"];
        put?: never;
        /** Create Report */
        post: operations["create_report_api_v1_reports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reports/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Report Jobs */
        get: operations["list_report_jobs_api_v1_reports_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reports/snapshots/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Snapshot */
        get: operations["snapshot_api_v1_reports_snapshots__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reports/{id}/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Run Report */
        post: operations["run_report_api_v1_reports__id__run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/retention/snapshots": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Snapshots */
        get: operations["snapshots_api_v1_retention_snapshots_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reviews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** History */
        get: operations["history_api_v1_reviews_get"];
        put?: never;
        /** Write */
        post: operations["write_api_v1_reviews_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Run */
        get: operations["run_api_v1_runs__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/schedules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Schedules */
        get: operations["list_schedules_api_v1_schedules_get"];
        put?: never;
        /** Create Schedule */
        post: operations["create_schedule_api_v1_schedules_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/schedules/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Pause Schedule */
        patch: operations["pause_schedule_api_v1_schedules__id__patch"];
        trace?: never;
    };
    "/api/v1/settings/integrations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Integrations */
        get: operations["integrations_api_v1_settings_integrations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/preferences": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Preferences */
        get: operations["preferences_api_v1_settings_preferences_get"];
        /** Save Preferences */
        put: operations["save_preferences_api_v1_settings_preferences_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/preferences/theme": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Save Theme */
        patch: operations["save_theme_api_v1_settings_preferences_theme_patch"];
        trace?: never;
    };
    "/api/v1/settings/retention": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Retention */
        get: operations["retention_api_v1_settings_retention_get"];
        /** Save Retention */
        put: operations["save_retention_api_v1_settings_retention_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Sources */
        get: operations["sources_api_v1_settings_sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Save Source */
        put: operations["save_source_api_v1_settings_sources__source_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Users */
        get: operations["list_users_api_v1_settings_users_get"];
        put?: never;
        /** Create User */
        post: operations["create_user_api_v1_settings_users_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/settings/users/{ident}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Change User */
        patch: operations["change_user_api_v1_settings_users__ident__patch"];
        trace?: never;
    };
    "/api/v1/silences": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Silences */
        get: operations["list_silences_api_v1_silences_get"];
        put?: never;
        /** Create Silence */
        post: operations["create_silence_api_v1_silences_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/silences/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Revoke Silence */
        delete: operations["revoke_silence_api_v1_silences__id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Sources */
        get: operations["sources_api_v1_sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sources/directory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Source Directory */
        get: operations["source_directory_api_v1_sources_directory_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/storage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Storage */
        get: operations["storage_api_v1_storage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/streaming": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Batches */
        get: operations["batches_api_v1_streaming_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/training-runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Training */
        get: operations["training_api_v1_training_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/views": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Views */
        get: operations["views_api_v1_views_get"];
        put?: never;
        /** Create View */
        post: operations["create_view_api_v1_views_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/views/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** View */
        get: operations["view_api_v1_views__id__get"];
        /** Edit View */
        put: operations["edit_view_api_v1_views__id__put"];
        post?: never;
        /** Delete View */
        delete: operations["delete_view_api_v1_views__id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/v1/crawl-jobs/claim": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Claim */
        post: operations["claim_internal_v1_crawl_jobs_claim_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/v1/crawl-jobs/{id}/complete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Complete */
        post: operations["complete_internal_v1_crawl_jobs__id__complete_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/v1/crawl-jobs/{id}/heartbeat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Heartbeat */
        post: operations["heartbeat_internal_v1_crawl_jobs__id__heartbeat_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ready */
        get: operations["ready_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AccountAccess */
        AccountAccess: {
            /** Disabled */
            disabled: boolean;
            /**
             * Role
             * @enum {string}
             */
            role: "viewer" | "analyst" | "operator" | "admin";
        };
        /** ActiveIncident */
        ActiveIncident: {
            /** Cause */
            cause: string;
            /** Id */
            id: string;
            /** State */
            state: string;
        };
        /** AlertCatalog */
        AlertCatalog: {
            /** Analytics */
            analytics: components["schemas"]["MetricDefinition"][];
            /**
             * Cadence Seconds
             * @default 30
             * @constant
             */
            cadence_seconds: 30;
            /** Destinations */
            destinations: string[];
            /** Operational */
            operational: components["schemas"]["OperationalDefinition"][];
            /** Request Id */
            request_id: string;
            /** Sources */
            sources: string[];
            /** Sources Truncated */
            sources_truncated: boolean;
        };
        /** AlertPage[DeliveryItem] */
        AlertPage_DeliveryItem_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["DeliveryItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** AlertPage[IncidentEventItem] */
        AlertPage_IncidentEventItem_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["IncidentEventItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** AlertPage[IncidentItem] */
        AlertPage_IncidentItem_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["IncidentItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** AlertPage[RuleItem] */
        AlertPage_RuleItem_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["RuleItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** AlertPage[SilenceItem] */
        AlertPage_SilenceItem_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["SilenceItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** AlertResponse[IncidentEventItem] */
        AlertResponse_IncidentEventItem_: {
            item: components["schemas"]["IncidentEventItem"];
            /** Request Id */
            request_id: string;
        };
        /** AlertResponse[IncidentItem] */
        AlertResponse_IncidentItem_: {
            item: components["schemas"]["IncidentItem"];
            /** Request Id */
            request_id: string;
        };
        /** AlertResponse[RuleItem] */
        AlertResponse_RuleItem_: {
            item: components["schemas"]["RuleItem"];
            /** Request Id */
            request_id: string;
        };
        /** AlertResponse[SilenceItem] */
        AlertResponse_SilenceItem_: {
            item: components["schemas"]["SilenceItem"];
            /** Request Id */
            request_id: string;
        };
        /** AnalyticsLimits */
        AnalyticsLimits: {
            /**
             * Lexical Max Rows
             * @default 10000
             */
            lexical_max_rows: number;
            /**
             * Max Bins
             * @default 20
             */
            max_bins: number;
            /**
             * Max Cohort Bytes
             * @default 4096
             */
            max_cohort_bytes: number;
            /**
             * Max Cohort Predicates
             * @default 8
             */
            max_cohort_predicates: number;
            /**
             * Max Cohort Values
             * @default 50
             */
            max_cohort_values: number;
            /**
             * Max Confidence Cohorts
             * @default 20
             */
            max_confidence_cohorts: number;
            /**
             * Max Model Versions
             * @default 100
             */
            max_model_versions: number;
            /**
             * Max Time Buckets
             * @default 400
             */
            max_time_buckets: number;
            /**
             * Max Top N
             * @default 50
             */
            max_top_n: number;
            /**
             * Max Window Days
             * @default 366
             */
            max_window_days: number;
        };
        /** AnalyticsPeriod */
        AnalyticsPeriod: {
            coverage: components["schemas"]["DatasetCoverage"];
            /** Eligible Count */
            eligible_count: number;
            /**
             * From
             * Format: date-time
             */
            from: string;
            /**
             * Period
             * @enum {string}
             */
            period: "current" | "prior";
            /** Points */
            points: components["schemas"]["AnalyticsPoint"][];
            /** Sample Count */
            sample_count: number;
            /**
             * State
             * @enum {string}
             */
            state: "ok" | "insufficient_data" | "insufficient_history";
            /**
             * To
             * Format: date-time
             */
            to: string;
        };
        /** AnalyticsPoint */
        AnalyticsPoint: {
            /** Bin Lower */
            bin_lower?: number | null;
            /** Bin Upper */
            bin_upper?: number | null;
            /**
             * Bin Upper Inclusive
             * @default false
             */
            bin_upper_inclusive: boolean;
            /** Bucket End */
            bucket_end?: string | null;
            /** Bucket Start */
            bucket_start?: string | null;
            distribution?: components["schemas"]["Distribution"] | null;
            drilldown?: components["schemas"]["ArticleFilters"] | null;
            /**
             * Drilldown Supported
             * @default true
             */
            drilldown_supported: boolean;
            /** Eligible Count */
            eligible_count: number;
            /**
             * Is Other
             * @default false
             */
            is_other: boolean;
            /** Key */
            key: string | null;
            /** Model Version Ids */
            model_version_ids?: {
                [key: string]: string | null;
            } | null;
            /** Numerator */
            numerator?: number | null;
            /** Sample Count */
            sample_count: number;
            /**
             * State
             * @enum {string}
             */
            state: "ok" | "insufficient_data";
            /** Value */
            value: number | null;
        };
        /** AnalyticsQuery */
        AnalyticsQuery: {
            /**
             * Bins
             * @default 10
             */
            bins: number;
            /**
             * Bucket
             * @default day
             * @enum {string}
             */
            bucket: "hour" | "day";
            /**
             * Comparison
             * @default none
             * @enum {string}
             */
            comparison: "none" | "previous_period";
            /**
             * Dimension
             * @default none
             * @enum {string}
             */
            dimension: "none" | "source" | "category" | "sentiment" | "time";
            /** Field */
            field?: ("title" | "author" | "summary" | "source" | "published_at" | "scraped_at" | "sentiment_label" | "sentiment_score" | "category_label" | "category_score") | null;
            filters?: components["schemas"]["ArticleFilters"];
            /** Label */
            label?: string | null;
            /**
             * Metric
             * @enum {string}
             */
            metric: "count" | "error_proportion" | "sentiment_proportion" | "category_proportion" | "field_completeness" | "latency_distribution" | "publication_delay" | "confidence_histogram" | "lexical_terms";
            /** Operator */
            operator?: ("count" | "proportion" | "distribution" | "histogram" | "frequency") | null;
            /**
             * Timezone
             * @default UTC
             */
            timezone: string;
            /**
             * Top N
             * @default 10
             */
            top_n: number;
        };
        /** AnalyticsResponse */
        AnalyticsResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            comparison?: components["schemas"]["Comparison"] | null;
            coverage: components["schemas"]["DatasetCoverage"];
            /**
             * Execution
             * @default direct
             * @constant
             */
            execution: "direct";
            lexical_policy?: components["schemas"]["LexicalPolicy"] | null;
            /** Observed At */
            observed_at: string | null;
            /** Periods */
            periods: components["schemas"]["AnalyticsPeriod"][];
            /** Request Id */
            request_id: string;
            /** Selected Model Versions */
            selected_model_versions: string[];
            /**
             * Selected Model Versions Complete
             * @default true
             * @constant
             */
            selected_model_versions_complete: true;
            spec: components["schemas"]["AnalyticsQuery"];
            time_bucketing?: components["schemas"]["TimeBucketing"];
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** AnalyticsSignal */
        AnalyticsSignal: {
            /** Field */
            field?: ("title" | "author" | "summary" | "source" | "published_at" | "scraped_at" | "sentiment_label" | "sentiment_score" | "category_label" | "category_score") | null;
            filters?: components["schemas"]["ArticleFilters"];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "analytics";
            /** Label */
            label?: string | null;
            /**
             * Metric
             * @enum {string}
             */
            metric: "count" | "error_proportion" | "sentiment_proportion" | "category_proportion" | "field_completeness";
        };
        /** AnnotationItem */
        AnnotationItem: {
            /** Body */
            body: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Owner Id */
            owner_id: string;
            /** Target Id */
            target_id: string;
            /**
             * Target Type
             * @enum {string}
             */
            target_type: "article" | "run" | "time_window" | "incident";
            time_range?: components["schemas"]["AnnotationWindow"] | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Version */
            version: number;
        };
        /** AnnotationList */
        AnnotationList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["AnnotationItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** AnnotationResponse */
        AnnotationResponse: {
            item: components["schemas"]["AnnotationItem"];
            /** Request Id */
            request_id: string;
        };
        /** AnnotationWindow */
        AnnotationWindow: {
            /**
             * From
             * Format: date-time
             */
            from: string;
            /**
             * To
             * Format: date-time
             */
            to: string;
        };
        /** AnnotationWrite */
        AnnotationWrite: {
            /** Body */
            body: string;
            /** Target Id */
            target_id: string;
            /**
             * Target Type
             * @enum {string}
             */
            target_type: "article" | "run" | "time_window" | "incident";
            time_range?: components["schemas"]["AnnotationWindow"] | null;
        };
        /** ArticleCount */
        ArticleCount: {
            /**
             * Type
             * @enum {string}
             */
            type: "exact" | "estimated" | "unavailable";
            /** Value */
            value?: number | null;
        };
        /** ArticleDetailItem */
        ArticleDetailItem: {
            /** Attempt Inferred At */
            attempt_inferred_at: string | null;
            /** Attempt Outcome */
            attempt_outcome: ("success" | "partial" | "failed") | null;
            /** Author */
            author: string | null;
            /** Category Label */
            category_label: string | null;
            /** Category Score */
            category_score: number | null;
            /** Has Error */
            has_error: boolean;
            /** Id */
            id: string;
            /** Inference Provenance */
            inference_provenance: {
                [key: string]: unknown;
            } | null;
            llm_analysis: components["schemas"]["LlmAnalysisDetail"];
            /** Model Version Ids */
            model_version_ids: {
                [key: string]: string | null;
            } | null;
            /** Observation Id */
            observation_id: string | null;
            /**
             * Origin
             * @enum {string}
             */
            origin: "raw" | "enriched" | "import";
            /** Provenance */
            provenance: {
                [key: string]: unknown;
            } | null;
            /** Published At */
            published_at: string | null;
            /** Quality Flags */
            quality_flags: string[];
            /** Receipt Id */
            receipt_id: string | null;
            /**
             * Receipt Status
             * @enum {string}
             */
            receipt_status: "not_applicable" | "linked" | "unresolved" | "quarantined";
            /** Received At */
            received_at: string | null;
            /** Result Id */
            result_id: string | null;
            /**
             * Result Selection
             * @enum {string}
             */
            result_selection: "canonical_revision_result" | "canonical_processing_result";
            /** Revision Id */
            revision_id: string | null;
            /** Scraped At */
            scraped_at: string | null;
            /** Sentiment Label */
            sentiment_label: string | null;
            /** Sentiment Score */
            sentiment_score: number | null;
            /** Source */
            source: string | null;
            /** Summary */
            summary: string | null;
            /** Text */
            text: string | null;
            /** Title */
            title: string | null;
            /** Transport */
            transport: {
                [key: string]: unknown;
            } | null;
            /** Url */
            url: string | null;
            /** Url Hash */
            url_hash: string | null;
        };
        /** ArticleDetailResponse */
        ArticleDetailResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["DatasetCoverage"];
            item: components["schemas"]["ArticleDetailItem"];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** ArticleFilters */
        ArticleFilters: {
            /** Category Labels */
            category_labels?: string[];
            /**
             * Category Score Max
             * @default null
             */
            category_score_max: number | null;
            /**
             * Category Score Min
             * @default null
             */
            category_score_min: number | null;
            /** Cohort */
            cohort?: (components["schemas"]["LabelCohort"] | components["schemas"]["ConfidenceCohort"] | components["schemas"]["ModelVersionCohort"] | components["schemas"]["QualityRuleCohort"])[];
            /**
             * From
             * @default null
             */
            from: string | null;
            /**
             * Grain
             * @default latest_article
             * @enum {string}
             */
            grain: "latest_article" | "revision" | "receipt";
            /**
             * Has Error
             * @default null
             */
            has_error: boolean | null;
            /** Model Version Ids */
            model_version_ids?: string[];
            /**
             * Q
             * @default null
             */
            q: string | null;
            /** Quality Flags */
            quality_flags?: string[];
            /** Sentiment Labels */
            sentiment_labels?: string[];
            /**
             * Sentiment Score Max
             * @default null
             */
            sentiment_score_max: number | null;
            /**
             * Sentiment Score Min
             * @default null
             */
            sentiment_score_min: number | null;
            /** Sources */
            sources?: string[];
            /**
             * Time Basis
             * @default scraped
             * @enum {string}
             */
            time_basis: "scraped" | "published" | "received";
            /**
             * To
             * @default null
             */
            to: string | null;
        };
        /**
         * ArticleItem
         * @description List and history projection deliberately has no article text/payload field.
         */
        ArticleItem: {
            /** Attempt Inferred At */
            attempt_inferred_at: string | null;
            /** Attempt Outcome */
            attempt_outcome: ("success" | "partial" | "failed") | null;
            /** Author */
            author: string | null;
            /** Category Label */
            category_label: string | null;
            /** Category Score */
            category_score: number | null;
            /** Has Error */
            has_error: boolean;
            /** Id */
            id: string;
            /** Inference Provenance */
            inference_provenance: {
                [key: string]: unknown;
            } | null;
            /** Model Version Ids */
            model_version_ids: {
                [key: string]: string | null;
            } | null;
            /** Observation Id */
            observation_id: string | null;
            /**
             * Origin
             * @enum {string}
             */
            origin: "raw" | "enriched" | "import";
            /** Provenance */
            provenance: {
                [key: string]: unknown;
            } | null;
            /** Published At */
            published_at: string | null;
            /** Quality Flags */
            quality_flags: string[];
            /** Receipt Id */
            receipt_id: string | null;
            /**
             * Receipt Status
             * @enum {string}
             */
            receipt_status: "not_applicable" | "linked" | "unresolved" | "quarantined";
            /** Received At */
            received_at: string | null;
            /** Result Id */
            result_id: string | null;
            /**
             * Result Selection
             * @enum {string}
             */
            result_selection: "canonical_revision_result" | "canonical_processing_result";
            /** Revision Id */
            revision_id: string | null;
            /** Scraped At */
            scraped_at: string | null;
            /** Sentiment Label */
            sentiment_label: string | null;
            /** Sentiment Score */
            sentiment_score: number | null;
            /** Source */
            source: string | null;
            /** Summary */
            summary: string | null;
            /** Title */
            title: string | null;
            /** Transport */
            transport: {
                [key: string]: unknown;
            } | null;
            /** Url */
            url: string | null;
            /** Url Hash */
            url_hash: string | null;
        };
        /** ArticleListResponse */
        ArticleListResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            count: components["schemas"]["ArticleCount"];
            coverage: components["schemas"]["DatasetCoverage"];
            /** Items */
            items: components["schemas"]["ArticleItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** ArticlePage */
        ArticlePage: {
            /**
             * Cursor
             * @default null
             */
            cursor: string | null;
            /**
             * Limit
             * @default 50
             */
            limit: number;
            /**
             * Sort
             * @default -scraped_at
             */
            sort: string;
        };
        /** Attempt */
        Attempt: {
            /** Attempt */
            attempt: number;
            /** Finished At */
            finished_at: string | null;
            /** Outcome */
            outcome: string;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
        };
        /** AuditItem */
        AuditItem: {
            /** Action */
            action: string;
            /** Actor Id */
            actor_id: string | null;
            /** After Redacted */
            after_redacted: {
                [key: string]: unknown;
            } | null;
            /** Before Redacted */
            before_redacted: {
                [key: string]: unknown;
            } | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Reason */
            reason: string | null;
            /** Request Id */
            request_id: string;
            /** Target */
            target: string;
        };
        /** AuditPage */
        AuditPage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["AuditItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** BatchDetail */
        BatchDetail: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            item: components["schemas"]["BatchView"];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
        };
        /** BatchPage */
        BatchPage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Items */
            items: components["schemas"]["BatchView"][];
            /** Next Cursor */
            next_cursor?: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
        };
        /** BatchView */
        BatchView: {
            /** Batch Id */
            batch_id: number;
            /** Checkpoint Generation */
            checkpoint_generation: string;
            /** Counters */
            counters: {
                [key: string]: number;
            };
            /** Id */
            id: string;
            /** Observed At */
            observed_at: string | null;
            /** Sinks */
            sinks: components["schemas"]["SinkView"][];
            /** Source Offsets */
            source_offsets: {
                [key: string]: unknown;
            }[];
            /** Status */
            status: string;
            /** Timing */
            timing: {
                [key: string]: number;
            };
        };
        /** CancelRequest */
        CancelRequest: Record<string, never>;
        /** Catalog */
        Catalog: {
            /** Items */
            items: components["schemas"]["CatalogItem"][];
            /** Request Id */
            request_id: string;
        };
        /** CatalogItem */
        CatalogItem: {
            /**
             * Format
             * @enum {string}
             */
            format: "legacy" | "committed";
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "raw" | "enriched";
        };
        /** CatalogResponse */
        CatalogResponse: {
            /**
             * Confidence Semantics
             * @default Model output confidence, never accuracy; separate selected model-kind/version cohorts.
             */
            confidence_semantics: string;
            /**
             * Grains
             * @default [
             *       "latest_article",
             *       "revision",
             *       "receipt"
             *     ]
             */
            grains: string[];
            lexical_policy: components["schemas"]["LexicalPolicy"];
            limits?: components["schemas"]["AnalyticsLimits"];
            /** Metrics */
            metrics: components["schemas"]["MetricDefinition"][];
            /** Request Id */
            request_id: string;
            time_bucketing?: components["schemas"]["TimeBucketing"];
        };
        /** ClaimResponse */
        ClaimResponse: {
            item: components["schemas"]["CrawlLease"] | null;
            /** Request Id */
            request_id: string;
        };
        /** ColumnPreference */
        ColumnPreference: {
            /**
             * Id
             * @enum {string}
             */
            id: "title" | "source" | "scraped_at" | "published_at" | "received_at" | "sentiment_score" | "category_score" | "id";
            /**
             * Visible
             * @default true
             */
            visible: boolean;
            /**
             * Width
             * @default 170
             */
            width: number;
        };
        /** Comparison */
        Comparison: {
            /** Absolute Change */
            absolute_change?: number | null;
            /** Relative Change */
            relative_change?: number | null;
            /**
             * State
             * @enum {string}
             */
            state: "ok" | "insufficient_history" | "zero_denominator" | "unsupported";
        };
        /** Completion */
        Completion: {
            /** Epoch */
            epoch: number;
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "succeeded" | "failed" | "cancelled" | "runtime_limit";
            /** Worker Id */
            worker_id: string;
        };
        /** CompletionResponse */
        CompletionResponse: {
            /** Accepted */
            accepted: boolean;
            /** Request Id */
            request_id: string;
        };
        /** ConfidenceCohort */
        ConfidenceCohort: {
            /**
             * Field
             * @enum {string}
             */
            field: "sentiment_score" | "category_score";
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "confidence";
            /**
             * Lower
             * @default null
             */
            lower: number | null;
            /**
             * Missing
             * @default false
             */
            missing: boolean;
            /**
             * Upper
             * @default null
             */
            upper: number | null;
            /**
             * Upper Inclusive
             * @default false
             */
            upper_inclusive: boolean;
        };
        /** ConfirmRequest */
        ConfirmRequest: {
            /**
             * Confirm
             * @constant
             */
            confirm: true;
            /** Preview Id */
            preview_id: string;
            /** Preview Token */
            preview_token: string;
            query: components["schemas"]["ReplayQuery"];
            /**
             * Reason
             * @enum {string}
             */
            reason: "investigation" | "recovery" | "model_validation";
        };
        /** CountSnapshot */
        CountSnapshot: {
            /** Counts */
            counts: {
                [key: string]: number;
            };
            coverage: components["schemas"]["SnapshotCoverage"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Definition Version */
            definition_version: string;
            /** Dimension Key */
            dimension_key: string;
            /**
             * Grain
             * @enum {string}
             */
            grain: "receipt" | "revision";
            /** Model Version Id */
            model_version_id: string;
            /** Source Watermark */
            source_watermark: string;
            /** Sums */
            sums: {
                [key: string]: number;
            };
            /**
             * Time Basis
             * @constant
             */
            time_basis: "received";
            /**
             * Time Bucket
             * Format: date-time
             */
            time_bucket: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Window End
             * Format: date-time
             */
            window_end: string;
        };
        /** CrawlCapability */
        CrawlCapability: {
            /** Available Spiders */
            available_spiders: string[];
            /**
             * Concurrency
             * @default 16
             */
            concurrency: number;
            /** Configured */
            configured: boolean;
            /**
             * Max Requests
             * @default 10000
             */
            max_requests: number;
            /**
             * Max Runtime Seconds
             * @default 3600
             */
            max_runtime_seconds: number;
            /**
             * Recovery Policy
             * @default Interrupted work blocks its source until its owner retries or an administrator resolves externally verified shutdown.
             */
            recovery_policy: string;
            /** Request Id */
            request_id: string;
            /** Spiders */
            spiders: string[];
        };
        /** CrawlItem */
        CrawlItem: {
            /** Artifact Id */
            artifact_id: string | null;
            /** Attempts */
            attempts: number;
            /** Cancel Requested */
            cancel_requested: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Elapsed Seconds */
            elapsed_seconds: number;
            /** Epoch */
            epoch: number;
            /** Error Code */
            error_code: string | null;
            /** Id */
            id: string;
            kind: components["schemas"]["JobKind"];
            /** Owner Id */
            owner_id: string;
            /** Run Id */
            run_id: string | null;
            /** Source Id */
            source_id: string;
            /** Spider */
            spider: string;
            /**
             * State
             * @enum {string}
             */
            state: "preview" | "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Worker Outcome */
            worker_outcome: ("succeeded" | "failed" | "cancelled" | "runtime_limit") | null;
        };
        /** CrawlLease */
        CrawlLease: {
            /** Epoch */
            epoch: number;
            /**
             * Heartbeat Seconds
             * @default 5
             */
            heartbeat_seconds: number;
            /** Id */
            id: string;
            /**
             * Lease Seconds
             * @default 30
             */
            lease_seconds: number;
            payload: components["schemas"]["CrawlPayload"];
            /** Run Id */
            run_id: string;
        };
        /** CrawlPage */
        CrawlPage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["CrawlItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** CrawlPayload */
        CrawlPayload: {
            /**
             * Concurrency
             * @default 4
             */
            concurrency: number;
            /**
             * Depth Limit
             * @default 3
             */
            depth_limit: number;
            /**
             * Download Timeout Seconds
             * @default 15
             */
            download_timeout_seconds: number;
            /**
             * Max Requests
             * @default 1000
             */
            max_requests: number;
            /**
             * Max Runtime Seconds
             * @default 300
             */
            max_runtime_seconds: number;
            /**
             * Spider
             * @enum {string}
             */
            spider: "cnn" | "foxnews" | "nbcnews" | "reuters" | "bbc" | "apnews" | "guardian" | "nytimes" | "washingtonpost" | "wsj" | "aljazeera" | "cbsnews";
        };
        /** CrawlResolution */
        CrawlResolution: {
            /** Expected Epoch */
            expected_epoch: number;
            /** Reason */
            reason: string;
            /** Shutdown Evidence */
            shutdown_evidence: string;
            /** Verified Shutdown */
            verified_shutdown: boolean;
        };
        /** CrawlSchedule */
        CrawlSchedule: {
            /**
             * Concurrency
             * @default 4
             */
            concurrency: number;
            /**
             * Depth Limit
             * @default 3
             */
            depth_limit: number;
            /**
             * Download Timeout Seconds
             * @default 15
             */
            download_timeout_seconds: number;
            /** Hour */
            hour: number;
            /**
             * Max Requests
             * @default 1000
             */
            max_requests: number;
            /**
             * Max Runtime Seconds
             * @default 300
             */
            max_runtime_seconds: number;
            /** Minute */
            minute: number;
            /**
             * Spider
             * @enum {string}
             */
            spider: "cnn" | "foxnews" | "nbcnews" | "reuters" | "bbc" | "apnews" | "guardian" | "nytimes" | "washingtonpost" | "wsj" | "aljazeera" | "cbsnews";
            /** Timezone */
            timezone: string;
        };
        /** CrawlScheduleItem */
        CrawlScheduleItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error Code */
            error_code: string | null;
            /** Id */
            id: string;
            /**
             * Job Type
             * @constant
             */
            job_type: "crawl";
            /** Next Run At */
            next_run_at: string | null;
            /** Owner Id */
            owner_id: string;
            /** Paused */
            paused: boolean;
            /** Schedule */
            schedule: {
                [key: string]: unknown;
            };
            spec: components["schemas"]["CrawlPayload"] | null;
            /**
             * Spec Valid
             * @default true
             */
            spec_valid: boolean;
            /** Timezone */
            timezone: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** CrawlSchedulePage */
        CrawlSchedulePage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["CrawlScheduleItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Policy */
            policy: string;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** CrawlScheduleResponse */
        CrawlScheduleResponse: {
            item: components["schemas"]["CrawlScheduleItem"];
            /** Request Id */
            request_id: string;
        };
        /** DashboardDocument */
        DashboardDocument: {
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: 1;
            /**
             * Time Semantics
             * @default fixed_utc_intervals_display_timezone_only
             * @constant
             */
            time_semantics: "fixed_utc_intervals_display_timezone_only";
            /** Widgets */
            widgets?: components["schemas"]["DashboardWidget"][];
        };
        /** DashboardItem */
        DashboardItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            document: components["schemas"]["DashboardDocument"];
            /**
             * Document State
             * @enum {string}
             */
            document_state: "draft" | "published";
            /** Draft Revision Id */
            draft_revision_id: string;
            /** Id */
            id: string;
            /** Owner Id */
            owner_id: string;
            /** Published Revision Id */
            published_revision_id: string | null;
            /** Title */
            title: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Version */
            version: number;
            /**
             * Visibility
             * @default private
             * @enum {string}
             */
            visibility: "private" | "shared";
        };
        /** DashboardList */
        DashboardList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["DashboardItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** DashboardResponse */
        DashboardResponse: {
            item: components["schemas"]["DashboardItem"];
            /** Request Id */
            request_id: string;
        };
        /** DashboardWidget */
        DashboardWidget: {
            config?: components["schemas"]["WidgetConfig"];
            /** Id */
            id: string;
            /**
             * Kind
             * @default chart
             * @constant
             */
            kind: "chart";
            layout?: components["schemas"]["WidgetLayout"];
            query: components["schemas"]["AnalyticsQuery"];
            /**
             * Query Schema Version
             * @default 1
             * @constant
             */
            query_schema_version: 1;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: 1;
            /** Title */
            title: string;
        };
        /** DashboardWrite */
        DashboardWrite: {
            document: components["schemas"]["DashboardDocument"];
            /** Title */
            title: string;
            /**
             * Visibility
             * @default private
             * @enum {string}
             */
            visibility: "private" | "shared";
        };
        /** DatasetCoverage */
        DatasetCoverage: {
            /**
             * Imports
             * @default []
             */
            imports: {
                [key: string]: unknown;
            }[];
            /**
             * Imports Truncated
             * @default false
             */
            imports_truncated: boolean;
            /** Partitions */
            partitions: {
                [key: string]: unknown;
            }[];
            /**
             * Provenance
             * @constant
             */
            provenance: "partial";
            /** Receipt Links */
            receipt_links: string;
            /**
             * Retention
             * @default {}
             */
            retention: {
                [key: string]: unknown;
            };
            /**
             * Status
             * @enum {string}
             */
            status: "unknown" | "complete" | "incomplete";
            /** Truncated */
            truncated: boolean;
            /** Window */
            window?: {
                [key: string]: unknown;
            } | null;
        };
        /** DeleteResponse */
        DeleteResponse: {
            /**
             * Deleted
             * @default true
             * @constant
             */
            deleted: true;
            /** Request Id */
            request_id: string;
        };
        /** DeliveryItem */
        DeliveryItem: {
            /** Attempts */
            attempts: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Destination */
            destination: string;
            /** Error Code */
            error_code: string | null;
            /** Id */
            id: string;
            /** Incident Id */
            incident_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "pending" | "sent" | "failed" | "suppressed";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** Distribution */
        Distribution: {
            /** Max */
            max: number | null;
            /** Min */
            min: number | null;
            /** P50 */
            p50: number | null;
            /** P95 */
            p95: number | null;
        };
        /** DriftResponse */
        DriftResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            baseline_filters: components["schemas"]["ArticleFilters"];
            /** Baseline Rows */
            baseline_rows: number;
            /**
             * Bin Boundaries
             * @constant
             */
            bin_boundaries: "lower_inclusive_upper_exclusive_last_inclusive";
            /** Bins */
            bins: number[];
            category: components["schemas"]["ModelDriftDistribution"];
            /**
             * Comparison Policy
             * @constant
             */
            comparison_policy: "same_model_previous_equal_window";
            confidence: components["schemas"]["ModelDriftDistribution"];
            coverage: components["schemas"]["DatasetCoverage"];
            /** Current Rows */
            current_rows: number;
            /** Excluded Confidence */
            excluded_confidence: number[];
            /** Excluded Labels */
            excluded_labels: number[];
            filters: components["schemas"]["ArticleFilters"];
            /** Kind */
            kind: string;
            /** Labels */
            labels: string[];
            /** Model Version Id */
            model_version_id: string;
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** Evaluation */
        Evaluation: {
            /** Cause */
            cause?: ("threshold" | "no_data") | null;
            /**
             * Evaluated At
             * Format: date-time
             */
            evaluated_at: string;
            evidence: components["schemas"]["Evidence"];
            /** Rule Version */
            rule_version?: number | null;
            /** Since */
            since?: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "normal" | "pending" | "firing" | "no_data" | "suppressed" | "disabled";
        };
        /** EvaluationResponse */
        EvaluationResponse: {
            /** Accuracy */
            accuracy: number | null;
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["DatasetCoverage"];
            /** Dimension */
            dimension: string;
            /**
             * Evidence Policy
             * @constant
             */
            evidence_policy: "immutable_review_version_exact_prediction_context";
            /** Excluded */
            excluded: {
                [key: string]: unknown;
            }[];
            /** Matrix */
            matrix: components["schemas"]["MatrixCell"][];
            /** Model Version Id */
            model_version_id: string;
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Sample Count */
            sample_count: number;
            /** Selected */
            selected: components["schemas"]["EvaluationSample"][];
            /** Selection */
            selection: components["schemas"]["ReviewSelection"][];
            /**
             * Selection Policy
             * @constant
             */
            selection_policy: "client_selected_no_probability_claim";
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** EvaluationSample */
        EvaluationSample: {
            /** Actual */
            actual: string;
            /** Predicted */
            predicted: string;
            /** Result Id */
            result_id: string;
            /** Review Id */
            review_id: string;
            /** Revision Id */
            revision_id: string;
            /** Sample Provenance */
            sample_provenance: {
                [key: string]: unknown;
            };
            /** Version */
            version: number;
        };
        /** EventPage */
        EventPage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Items */
            items: components["schemas"]["EventView"][];
            /** Next Cursor */
            next_cursor?: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
        };
        /** EventView */
        EventView: {
            /** Article Event Id */
            article_event_id?: string | null;
            /** Article Revision Id */
            article_revision_id?: string | null;
            /** Batch Id */
            batch_id: number | null;
            /** Checkpoint Generation */
            checkpoint_generation: string | null;
            /** Event Id */
            event_id: string;
            /** Kind */
            kind: string;
            /** Message Preview */
            message_preview: string;
            /**
             * Observed At
             * Format: date-time
             */
            observed_at: string;
            /** Run Id */
            run_id: string | null;
            /** Service */
            service: string;
            /** Severity */
            severity: string;
        };
        /** Evidence */
        Evidence: {
            /** Collector Observed At */
            collector_observed_at?: string | null;
            /**
             * Coverage
             * @enum {string}
             */
            coverage: "observed" | "complete" | "incomplete" | "unknown";
            dataset_coverage?: components["schemas"]["DatasetCoverage"] | null;
            /** Definition */
            definition: string;
            /**
             * Definition Version
             * @default alert-scalar-v1
             * @constant
             */
            definition_version: "alert-scalar-v1";
            /**
             * Eligible Count
             * @default 0
             */
            eligible_count: number;
            expected_schedule?: components["schemas"]["SourceSchedule"] | null;
            /** Observed At */
            observed_at?: string | null;
            query?: components["schemas"]["AnalyticsQuery"] | null;
            /** Reason */
            reason?: string | null;
            /**
             * Sample Count
             * @default 0
             */
            sample_count: number;
            /** Selected Model Versions */
            selected_model_versions?: string[];
            /** Source Freshness Threshold Seconds */
            source_freshness_threshold_seconds?: number | null;
            /** Source Id */
            source_id?: string | null;
            /** Stage */
            stage?: string | null;
            /** Unit */
            unit: string;
            /** Value */
            value?: number | null;
            /** Watermark */
            watermark?: string | null;
            /**
             * Window From
             * Format: date-time
             */
            window_from: string;
            /**
             * Window To
             * Format: date-time
             */
            window_to: string;
        };
        /** ExportRequest */
        ExportRequest: {
            /** Columns */
            columns: string[];
            /**
             * Confirm Large
             * @default false
             */
            confirm_large: boolean;
            filters?: components["schemas"]["ArticleFilters"];
            /**
             * Format
             * @default csv
             * @enum {string}
             */
            format: "csv" | "jsonl" | "parquet";
            /** Row Ids */
            row_ids?: string[];
            /**
             * Scope
             * @default filtered
             * @enum {string}
             */
            scope: "filtered" | "selected";
            /**
             * Sort
             * @default -scraped_at
             */
            sort: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Heartbeat */
        Heartbeat: {
            /**
             * Elapsed Seconds
             * @default 0
             */
            elapsed_seconds: number;
            /** Epoch */
            epoch: number;
            /** Worker Id */
            worker_id: string;
        };
        /** HeartbeatResponse */
        HeartbeatResponse: {
            /** Cancel Requested */
            cancel_requested: boolean;
            /** Request Id */
            request_id: string;
        };
        /** HistoryScope */
        HistoryScope: {
            /**
             * Complete
             * @constant
             */
            complete: false;
            /**
             * Scope
             * @enum {string}
             */
            scope: "catalog_files" | "retained_database_count_snapshots";
        };
        /** IdentityResponse */
        IdentityResponse: {
            /** Csrf Token */
            csrf_token: string;
            /**
             * Density
             * @default comfortable
             */
            density: string;
            /** Permissions */
            permissions: string[];
            /** Request Id */
            request_id: string;
            /** Theme */
            theme?: string | null;
            /** Timezone */
            timezone: string;
            user: components["schemas"]["UserResponse"];
        };
        /** ImportClock */
        ImportClock: {
            /** Catalog Id */
            catalog_id?: string | null;
            /** Certification */
            certification?: string | null;
            /** Complete Through */
            complete_through?: string | null;
            /** Complete Through Scope */
            complete_through_scope?: string | null;
            /** Earliest */
            earliest?: string | null;
            /** Error Code */
            error_code?: string | null;
            /** Latest */
            latest?: string | null;
            /** Missing Clocks */
            missing_clocks?: boolean | null;
            /** Partial */
            partial: boolean;
            /** Quarantined */
            quarantined?: number | null;
            /** Received At */
            received_at?: string | null;
            /** Rows Total */
            rows_total?: number | null;
        };
        /** ImportHistory */
        ImportHistory: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["HistoryScope"];
            /** Items */
            items: components["schemas"]["Manifest"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
        };
        /** ImportRequest */
        ImportRequest: {
            /** Catalog Id */
            catalog_id: string;
        };
        /** IncidentEventItem */
        IncidentEventItem: {
            /** Actor Id */
            actor_id: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Id */
            id: string;
            /** Incident Id */
            incident_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "fired" | "resolved" | "acknowledged" | "note" | "notification" | "notification_suppressed";
            /** Note */
            note: string | null;
        };
        /** IncidentItem */
        IncidentItem: {
            /** Acknowledged At */
            acknowledged_at: string | null;
            /** Acknowledged By */
            acknowledged_by: string | null;
            /** Active Silence Until */
            active_silence_until: string | null;
            /**
             * Cause
             * @enum {string}
             */
            cause: "threshold" | "no_data";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Fingerprint */
            fingerprint: string;
            /** Id */
            id: string;
            latest_evaluation: components["schemas"]["Evaluation"];
            /** Resolved At */
            resolved_at: string | null;
            /** Rule Id */
            rule_id: string;
            /** Rule Version */
            rule_version: number;
            /**
             * State
             * @enum {string}
             */
            state: "firing" | "resolved";
            trigger: components["schemas"]["Trigger"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** IntegrationStatus */
        IntegrationStatus: {
            /** Alert Destinations */
            alert_destinations: string[];
            /** Artifact Storage Configured */
            artifact_storage_configured: boolean;
            /** Crawl Workers */
            crawl_workers: string[];
            /** Import Catalog */
            import_catalog: string[];
            /** Prometheus Configured */
            prometheus_configured: boolean;
            /** Request Id */
            request_id: string;
        };
        /** InterruptedCrawl */
        InterruptedCrawl: {
            /** Epoch */
            epoch: number;
            /** Finished At */
            finished_at: string | null;
            /** Id */
            id: string;
            /** Owner Id */
            owner_id: string;
            /** Spider */
            spider: string;
            /** Worker */
            worker: string;
            /** Worker Outcome */
            worker_outcome: string | null;
        };
        /** InterruptedCrawls */
        InterruptedCrawls: {
            /** Items */
            items: components["schemas"]["InterruptedCrawl"][];
            /** Request Id */
            request_id: string;
            /** Truncated */
            truncated: boolean;
        };
        /** JobActivity */
        JobActivity: {
            /** History */
            history: components["schemas"]["Attempt"][];
            item: components["schemas"]["JobItem"];
            /** Last Chunk Artifacts */
            last_chunk_artifacts: number | null;
            /** Last Chunk Payloads */
            last_chunk_payloads: number | null;
            /** Progress */
            progress: {
                [key: string]: number;
            };
            /** Request Id */
            request_id: string;
            /** Worker Outcome */
            worker_outcome: string | null;
        };
        /** JobItem */
        JobItem: {
            /** Artifact Id */
            artifact_id: string | null;
            /** Attempts */
            attempts: number;
            /** Cancel Requested */
            cancel_requested: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error Code */
            error_code: string | null;
            /** Id */
            id: string;
            kind: components["schemas"]["JobKind"];
            /** Owner Id */
            owner_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "preview" | "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * JobKind
         * @enum {string}
         */
        JobKind: "export" | "report" | "crawl" | "replay" | "import" | "retention" | "alert_evaluation" | "alert_delivery";
        /** JobPage */
        JobPage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["JobItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** JobResponse */
        JobResponse: {
            item: components["schemas"]["JobItem"];
            /** Request Id */
            request_id: string;
        };
        /** LabelCohort */
        LabelCohort: {
            /**
             * Field
             * @enum {string}
             */
            field: "source" | "category_label" | "sentiment_label";
            /**
             * Include Null
             * @default false
             */
            include_null: boolean;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "labels";
            /**
             * Operator
             * @default in
             * @enum {string}
             */
            operator: "in" | "not_in";
            /** Values */
            values?: string[];
        };
        /** LexicalPolicy */
        LexicalPolicy: {
            /**
             * Case Policy
             * @default ASCII lowercase; non-ASCII letters are separators
             * @constant
             */
            case_policy: "ASCII lowercase; non-ASCII letters are separators";
            /**
             * Counting
             * @default distinct_grain_rows_containing_term
             * @constant
             */
            counting: "distinct_grain_rows_containing_term";
            /**
             * Fields
             * @default [
             *       "title"
             *     ]
             */
            fields: string[];
            /**
             * Label
             * @default lexical terms
             * @constant
             */
            label: "lexical terms";
            /**
             * Max Rows
             * @default 10000
             */
            max_rows: number;
            /**
             * Max Title Characters
             * @default 512
             */
            max_title_characters: number;
            /** Stopwords */
            stopwords: string[];
            /**
             * Token Pattern
             * @default [a-z]{2,32}
             */
            token_pattern: string;
            /**
             * Version
             * @default title-ascii-v1
             * @constant
             */
            version: "title-ascii-v1";
        };
        /** LlmAnalysisContent */
        LlmAnalysisContent: {
            /** Caveats */
            caveats: string[];
            /** Entities */
            entities: string[];
            /** Key Points */
            key_points: string[];
            /** Sentiment */
            sentiment: string;
            /** Summary */
            summary: string;
        };
        /** LlmAnalysisDetail */
        LlmAnalysisDetail: {
            analysis?: components["schemas"]["LlmAnalysisContent"] | null;
            /** Error */
            error?: string | null;
            evidence?: components["schemas"]["LlmAnalysisEvidence"] | null;
            /** Inferred At */
            inferred_at?: string | null;
            /** Model */
            model?: string | null;
            /** Raw Analysis */
            raw_analysis?: string | null;
            /** Schema Version */
            schema_version?: number | string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "unavailable" | "disabled" | "expired" | "error" | "malformed" | "unknown_version" | "too_large";
        };
        /** LlmAnalysisEvidence */
        LlmAnalysisEvidence: {
            /**
             * Origin
             * @enum {string}
             */
            origin: "enriched" | "import";
            /** Processing Id */
            processing_id: string;
            /** Receipt Id */
            receipt_id: string;
            /** Revision Id */
            revision_id: string;
        };
        /** LoginRequest */
        LoginRequest: {
            /** Email */
            email: string;
            /** New Password */
            new_password?: string | null;
            /**
             * Password
             * Format: password
             */
            password: string;
        };
        /** LogoutResponse */
        LogoutResponse: {
            /** Request Id */
            request_id: string;
            /** Status */
            status: string;
        };
        /** Manifest */
        Manifest: {
            coverage: components["schemas"]["ImportClock"];
            /** File Hash */
            file_hash: string;
            /** Id */
            id: string;
            /** Path Id */
            path_id: string;
            /** Row Cursor */
            row_cursor: number;
            /** Status */
            status: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** MatrixCell */
        MatrixCell: {
            /** Actual */
            actual: string;
            /** Count */
            count: number;
            /** Predicted */
            predicted: string;
        };
        /** MetricDefinition */
        MetricDefinition: {
            /** Denominator */
            denominator: string;
            /** Dimensions */
            dimensions: ("none" | "source" | "category" | "sentiment" | "time")[];
            /**
             * Drilldown Supported
             * @default true
             */
            drilldown_supported: boolean;
            /**
             * Fields
             * @default []
             */
            fields: ("title" | "author" | "summary" | "source" | "published_at" | "scraped_at" | "sentiment_label" | "sentiment_score" | "category_label" | "category_score")[];
            /**
             * Id
             * @enum {string}
             */
            id: "count" | "error_proportion" | "sentiment_proportion" | "category_proportion" | "field_completeness" | "latency_distribution" | "publication_delay" | "confidence_histogram" | "lexical_terms";
            /**
             * Operator
             * @enum {string}
             */
            operator: "count" | "proportion" | "distribution" | "histogram" | "frequency";
            /**
             * Requires Label
             * @default false
             */
            requires_label: boolean;
            /** Unit */
            unit: string;
        };
        /** MetricPoint */
        MetricPoint: {
            /** Labels */
            labels: {
                [key: string]: string;
            };
            /** Name */
            name: string;
            /**
             * Timestamp
             * Format: date-time
             */
            timestamp: string;
            /** Value */
            value: number | null;
        };
        /** MetricsView */
        MetricsView: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Observed At */
            observed_at: string | null;
            /** Reason */
            reason?: string | null;
            /** Request Id */
            request_id: string;
            /** Series */
            series?: components["schemas"]["MetricPoint"][];
            /**
             * State
             * @enum {string}
             */
            state: "ok" | "stale" | "empty" | "unavailable" | "disconnected" | "insufficient-history";
            /** Warnings */
            warnings: string[];
        };
        /** ModelDetailResponse */
        ModelDetailResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["DatasetCoverage"];
            item: components["schemas"]["ModelItem"];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Review Choices */
            review_choices: components["schemas"]["ReviewChoice"][];
            /** Reviews Truncated */
            reviews_truncated: boolean;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** ModelDriftDistribution */
        ModelDriftDistribution: {
            /**
             * Baseline Counts
             * @default []
             */
            baseline_counts: number[];
            /**
             * Current Counts
             * @default []
             */
            current_counts: number[];
            /** Divergence */
            divergence: number | null;
            /** Logarithm Base */
            logarithm_base: number;
            /** Minimum Samples */
            minimum_samples: number;
            /** Reason */
            reason: string | null;
            /** Sample Counts */
            sample_counts: number[];
            /** Smoothing Alpha */
            smoothing_alpha: number;
            /**
             * State
             * @enum {string}
             */
            state: "ok" | "unavailable";
        };
        /** ModelItem */
        ModelItem: {
            /** Artifact Hash */
            artifact_hash: string | null;
            /** Config Version */
            config_version?: string | null;
            /** Id */
            id: string;
            /** Kind */
            kind: string;
            /** Labels */
            labels: string[];
            /** Preprocessing Version */
            preprocessing_version?: string | null;
            /** Role */
            role: string;
            /** Source */
            source: string;
            /** Tokenizer Version */
            tokenizer_version?: string | null;
            /**
             * Training Link State
             * @enum {string}
             */
            training_link_state: "unknown" | "verified_export";
            /** Training Run Id */
            training_run_id?: string | null;
            /**
             * Version State
             * @enum {string}
             */
            version_state: "known" | "unregistered" | "legacy_unknown";
        };
        /** ModelVersionCohort */
        ModelVersionCohort: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "model_version";
            /**
             * Model Kind
             * @enum {string}
             */
            model_kind: "sentiment" | "topic";
            /** Version */
            version: string | null;
        };
        /** ModelsResponse */
        ModelsResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["DatasetCoverage"];
            /** Items */
            items: components["schemas"]["ModelItem"][];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Truncated */
            truncated: boolean;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** NoteWrite */
        NoteWrite: {
            /** Note */
            note: string;
        };
        /** ObservedComparison */
        ObservedComparison: {
            /** Comparison State */
            comparison_state: string;
            /** Current Receipts */
            current_receipts: number;
            /**
             * From
             * Format: date-time
             */
            from: string;
            /** Last Successful Delivery */
            last_successful_delivery: string | null;
            /**
             * Prior From
             * Format: date-time
             */
            prior_from: string;
            /** Prior Receipts */
            prior_receipts: number;
            /** Prior Receipts Per Second */
            prior_receipts_per_second: number;
            /** Receipts Per Second */
            receipts_per_second: number;
            /**
             * To
             * Format: date-time
             */
            to: string;
        };
        /** OperationalCoverage */
        OperationalCoverage: {
            /** Detail */
            detail: string;
            /**
             * Scope
             * @enum {string}
             */
            scope: "operational_events" | "collector_metrics";
            /**
             * Status
             * @enum {string}
             */
            status: "unknown" | "partial";
        };
        /** OperationalDefinition */
        OperationalDefinition: {
            /** Definition */
            definition: string;
            /**
             * Id
             * @enum {string}
             */
            id: "model_availability" | "model_latency" | "spark_backlog" | "analytics_lag" | "source_freshness";
            /** Stage */
            stage: string;
            /** Unit */
            unit: string;
        };
        /** OperationalSignal */
        OperationalSignal: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "operational";
            /**
             * Metric
             * @enum {string}
             */
            metric: "model_availability" | "model_latency" | "spark_backlog" | "analytics_lag" | "source_freshness";
            /** Source */
            source?: string | null;
        };
        /** OperationsFilters */
        OperationsFilters: {
            /**
             * Batch Id
             * @default null
             */
            batch_id: number | null;
            /**
             * Checkpoint Generation
             * @default null
             */
            checkpoint_generation: string | null;
            /**
             * Cursor
             * @default null
             */
            cursor: string | null;
            /**
             * From
             * @default null
             */
            from: string | null;
            /**
             * Limit
             * @default 50
             */
            limit: number;
            /**
             * Q
             * @default
             */
            q: string;
            /**
             * Run Id
             * @default null
             */
            run_id: string | null;
            /**
             * Service
             * @default null
             */
            service: string | null;
            /**
             * Severity
             * @default null
             */
            severity: ("debug" | "info" | "warning" | "error" | "critical") | null;
            /** Sources */
            sources?: string[];
            /**
             * To
             * @default null
             */
            to: string | null;
        };
        /** OverviewView */
        OverviewView: {
            /** Active Incidents */
            active_incidents?: components["schemas"]["ActiveIncident"][];
            /** Analytics Lag */
            analytics_lag?: number | null;
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Backlog */
            backlog?: number | null;
            comparison?: components["schemas"]["ObservedComparison"] | null;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Failures */
            failures: components["schemas"]["EventView"][];
            /**
             * Incidents Available
             * @default true
             */
            incidents_available: boolean;
            /**
             * Incidents Truncated
             * @default false
             */
            incidents_truncated: boolean;
            metrics: components["schemas"]["MetricsView"];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Stages */
            stages: components["schemas"]["StageView"][];
            /** Warnings */
            warnings: string[];
        };
        /** PauseRequest */
        PauseRequest: {
            /** Paused */
            paused: boolean;
        };
        /** PolicyResponse */
        PolicyResponse: {
            /** Artifact Expiry Permitted */
            artifact_expiry_permitted: boolean;
            /** Minimum Raw Payload Days */
            minimum_raw_payload_days: number | null;
            policy: components["schemas"]["PolicyView"];
            /** Request Id */
            request_id: string;
            /**
             * Source
             * @enum {string}
             */
            source: "startup" | "administrator";
            /** Version */
            version: number;
        };
        /** PolicyView */
        PolicyView: {
            /** Aggregate Definition */
            aggregate_definition: string;
            /** Aggregate Dimensions */
            aggregate_dimensions: string[];
            /** Aggregate Grains */
            aggregate_grains: ("receipt" | "revision")[];
            /**
             * Aggregate Semantics
             * @constant
             */
            aggregate_semantics: "snapshot";
            /**
             * Aggregate Time Basis
             * @constant
             */
            aggregate_time_basis: "received";
            /**
             * Article Detail
             * @constant
             */
            article_detail: "blocked_unaggregated_queries";
            /**
             * Artifacts
             * @enum {string}
             */
            artifacts: "enabled" | "disabled";
            /** Chunk Rows */
            chunk_rows: number;
            /**
             * Live Dashboard Substitution
             * @constant
             */
            live_dashboard_substitution: false;
            /**
             * Operational Events
             * @constant
             */
            operational_events: "blocked_explanatory_evidence";
            /**
             * Raw Payload
             * @enum {string}
             */
            raw_payload: "enabled" | "disabled";
            /** Raw Payload Days */
            raw_payload_days: number | null;
            /**
             * Replay After Payload Expiry
             * @constant
             */
            replay_after_payload_expiry: "unavailable";
            /** Retained */
            retained: string;
        };
        /** Preferences */
        Preferences: {
            /**
             * Density
             * @default comfortable
             * @enum {string}
             */
            density: "comfortable" | "compact";
            /**
             * Theme
             * @default system
             * @enum {string}
             */
            theme: "system" | "light" | "dark";
            /**
             * Timezone
             * @default UTC
             */
            timezone: string;
        };
        /** PreviewRequest */
        PreviewRequest: {
            query: components["schemas"]["ReplayQuery"];
            /**
             * Rate Per Second
             * @default 10
             */
            rate_per_second: number;
        };
        /** PreviewResponse */
        PreviewResponse: {
            evaluation: components["schemas"]["Evaluation"];
            /** Request Id */
            request_id: string;
        };
        /** ProblemBody */
        ProblemBody: {
            /** Detail */
            detail: string;
            /**
             * Errors
             * @default null
             */
            errors: {
                [key: string]: string;
            }[] | null;
            /** Request Id */
            request_id: string;
            /**
             * Stale
             * @default null
             */
            stale: boolean | null;
            /** Status */
            status: number;
            /** Title */
            title: string;
            /** Type */
            type: string;
        };
        /** QualityFinding */
        QualityFinding: {
            drilldown: components["schemas"]["ArticleFilters"] | null;
            /** Eligible Count */
            eligible_count: number;
            /** Eligible Scope */
            eligible_scope: string;
            /**
             * Evidence Scope
             * @enum {string}
             */
            evidence_scope: "selected_row" | "retained_history";
            /** Reason */
            reason?: string | null;
            /**
             * Rule
             * @enum {string}
             */
            rule: "missing_publication" | "invalid_timestamp" | "invalid_confidence" | "partial_enrichment" | "cross_url_fingerprint" | "same_url_revisions" | "repeated_receipt" | "quarantined_receipt";
            /** Sample Count */
            sample_count: number | null;
            /**
             * State
             * @enum {string}
             */
            state: "ok" | "unavailable";
            /** Title */
            title: string;
            /**
             * Version
             * @default 1
             * @constant
             */
            version: 1;
        };
        /** QualityResponse */
        QualityResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["DatasetCoverage"];
            filters: components["schemas"]["ArticleFilters"];
            /** Findings */
            findings: components["schemas"]["QualityFinding"][];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /**
             * Rule Version
             * @default 1
             * @constant
             */
            rule_version: 1;
            /** Sample Count */
            sample_count: number;
            /** Sources */
            sources: components["schemas"]["QualitySource"][];
            /** Sources Truncated */
            sources_truncated: boolean;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** QualityRuleCohort */
        QualityRuleCohort: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "quality_rule";
            /**
             * Rule
             * @enum {string}
             */
            rule: "missing_publication" | "invalid_timestamp" | "invalid_confidence" | "partial_enrichment" | "cross_url_fingerprint" | "same_url_revisions" | "repeated_receipt" | "quarantined_receipt";
            /**
             * Version
             * @constant
             */
            version: 1;
        };
        /** QualitySource */
        QualitySource: {
            /** Flagged Count */
            flagged_count: number;
            /** Sample Count */
            sample_count: number;
            /** Source */
            source: string | null;
        };
        /** QuarantineItem */
        QuarantineItem: {
            /** Id */
            id: string;
            /** Payload Hash */
            payload_hash: string;
            /** Preview */
            preview: string;
            /**
             * Preview Policy
             * @default structure_only_v1
             * @constant
             */
            preview_policy: "structure_only_v1";
            /** Reason */
            reason: string;
            /** Retry Status */
            retry_status: string;
        };
        /** QuarantineResponse */
        QuarantineResponse: {
            item: components["schemas"]["QuarantineItem"];
            /** Request Id */
            request_id: string;
        };
        /** ReplayExample */
        ReplayExample: {
            /** Receipt Id */
            receipt_id: string;
            /** Retained */
            retained: boolean;
        };
        /** ReplayLimits */
        ReplayLimits: {
            /** Max Selection */
            max_selection: number;
            /** Preview Ttl Seconds */
            preview_ttl_seconds: number;
            /** Rate Per Second */
            rate_per_second: number;
        };
        /** ReplayOutcome */
        ReplayOutcome: {
            /** Item Id */
            item_id: string;
            /** Outcome */
            outcome: {
                [key: string]: unknown;
            };
            /** Replay Id */
            replay_id: string;
            /** State */
            state: string;
        };
        /** ReplayOutcomes */
        ReplayOutcomes: {
            /** Counts */
            counts: {
                [key: string]: number;
            };
            /**
             * Delivery Semantics
             * @default At-least-once. Sent is an acknowledged lower bound; send_attempts include pre-send intent. Uncertainty may include unsent intent. Lease fencing cannot retract a Kafka send.
             */
            delivery_semantics: string;
            /** Items */
            items: components["schemas"]["ReplayOutcome"][];
            /** Request Id */
            request_id: string;
        };
        /** ReplayPreview */
        ReplayPreview: {
            /** Count */
            count: number;
            /** Examples */
            examples: components["schemas"]["ReplayExample"][];
            /** Expired */
            expired: boolean;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            limits: components["schemas"]["ReplayLimits"];
            /** Preview Id */
            preview_id: string;
            /** Preview Token */
            preview_token: string;
            /** Request Id */
            request_id: string;
            /** Retained Count */
            retained_count: number;
            /**
             * State
             * @enum {string}
             */
            state: "preview" | "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted";
            /** Unavailable Count */
            unavailable_count: number;
        };
        /** ReplayQuery */
        ReplayQuery: {
            /**
             * Origin
             * @default raw
             * @enum {string}
             */
            origin: "raw" | "enriched";
            /** Receipt Ids */
            receipt_ids?: string[] | null;
            /** Received From */
            received_from?: string | null;
            /** Received To */
            received_to?: string | null;
            /** Sources */
            sources?: string[];
        };
        /** ReportItem */
        ReportItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Dashboard Revision Id */
            dashboard_revision_id: string | null;
            /** Id */
            id: string;
            /** Owner Id */
            owner_id: string;
            /** Query Spec */
            query_spec: {
                [key: string]: unknown;
            };
            /** Title */
            title: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Version */
            version: number;
            /** Visibility */
            visibility: string;
        };
        /** ReportJobsList */
        ReportJobsList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["JobItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** ReportList */
        ReportList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["ReportItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** ReportRequest */
        ReportRequest: {
            /** Dashboard Revision Id */
            dashboard_revision_id?: string | null;
            document?: components["schemas"]["DashboardDocument"] | null;
            /** Title */
            title: string;
        };
        /** ReportSnapshot */
        ReportSnapshot: {
            /**
             * Accepted At
             * Format: date-time
             */
            accepted_at: string;
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Dashboard Revision Id */
            dashboard_revision_id: string | null;
            /** Definition Version */
            definition_version: number;
            document: components["schemas"]["DashboardDocument"];
            /** Report Id */
            report_id: string;
            /**
             * Schema Version
             * @constant
             */
            schema_version: 1;
            /** Title */
            title: string;
            /** Widgets */
            widgets: components["schemas"]["ReportWidgetSnapshot"][];
        };
        /** ReportSnapshotResponse */
        ReportSnapshotResponse: {
            item: components["schemas"]["ReportSnapshot"];
            /** Request Id */
            request_id: string;
        };
        /** ReportWidgetSnapshot */
        ReportWidgetSnapshot: {
            data: components["schemas"]["AnalyticsResponse"];
            definition: components["schemas"]["MetricDefinition"];
            widget: components["schemas"]["DashboardWidget"];
        };
        /** RetentionPayload */
        RetentionPayload: Record<string, never>;
        /** RetentionWrite */
        RetentionWrite: {
            /** Artifacts */
            artifacts: boolean;
            /** Raw Payload Days */
            raw_payload_days: number | null;
            /** Reason */
            reason: string;
            /** Version */
            version: number;
        };
        /** RetryRequest */
        RetryRequest: {
            /**
             * Acknowledge Side Effects
             * @default false
             */
            acknowledge_side_effects: boolean;
        };
        /** ReviewChoice */
        ReviewChoice: {
            /** Dimension */
            dimension: string;
            /** Label */
            label: string;
            /** Result Id */
            result_id: string | null;
            /** Review Id */
            review_id: string;
            /**
             * Reviewed At
             * Format: date-time
             */
            reviewed_at: string;
            /** Revision Id */
            revision_id: string;
            /** Version */
            version: number;
        };
        /**
         * ReviewEvidence
         * @description Required exact context returned by the displayed article detail.
         */
        ReviewEvidence: {
            /** Model Version Ids */
            model_version_ids: {
                [key: string]: string | null;
            } | null;
            /** Result Id */
            result_id: string | null;
            /** Revision Id */
            revision_id: string;
        };
        /** ReviewHistoryResponse */
        ReviewHistoryResponse: {
            /** History */
            history: components["schemas"]["ReviewItem"][];
            /** History Truncated */
            history_truncated: boolean;
            /** Items */
            items: components["schemas"]["ReviewItem"][];
            /** Request Id */
            request_id: string;
        };
        /** ReviewItem */
        ReviewItem: {
            /** Dimension */
            dimension: string;
            /** Id */
            id: string;
            /** Label */
            label: string;
            /** Model Version Id */
            model_version_id: string | null;
            /**
             * Reviewed At
             * Format: date-time
             */
            reviewed_at: string;
            /** Reviewer Id */
            reviewer_id: string;
            /** Revision Id */
            revision_id: string;
            /** Sample Provenance */
            sample_provenance: {
                [key: string]: unknown;
            };
            /** Version */
            version: number;
        };
        /** ReviewResponse */
        ReviewResponse: {
            item: components["schemas"]["ReviewItem"];
            /** Request Id */
            request_id: string;
        };
        /** ReviewSample */
        ReviewSample: {
            filters: components["schemas"]["ArticleFilters"];
            /**
             * Rule Version
             * @constant
             */
            rule_version: 1;
            /** Watermark */
            watermark: string;
        };
        /** ReviewSelection */
        ReviewSelection: {
            /** Review Id */
            review_id: string;
            /** Version */
            version: number;
        };
        /** ReviewWrite */
        ReviewWrite: {
            /** Article Id */
            article_id: string;
            /**
             * Dimension
             * @enum {string}
             */
            dimension: "sentiment" | "category";
            expected_evidence: components["schemas"]["ReviewEvidence"];
            /** Expected Version */
            expected_version: number;
            /** Label */
            label: string;
            /** Model Version Id */
            model_version_id?: string | null;
            /** Review Id */
            review_id?: string | null;
            sample: components["schemas"]["ReviewSample"];
        };
        /** RevisionItem */
        RevisionItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Created By */
            created_by: string;
            /** Dashboard Id */
            dashboard_id: string;
            document: components["schemas"]["DashboardDocument"];
            /** Id */
            id: string;
            /** Is Current Published */
            is_current_published: boolean;
            /** Version */
            version: number;
        };
        /** RevisionList */
        RevisionList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["RevisionItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** RuleItem */
        RuleItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            evaluation: components["schemas"]["Evaluation"] | null;
            /** Id */
            id: string;
            /**
             * Next Evaluation At
             * Format: date-time
             */
            next_evaluation_at: string;
            /** Owner Id */
            owner_id: string;
            /** Schedule Error */
            schedule_error: ("owner_unavailable" | "invalid_rule") | null;
            spec: components["schemas"]["RuleWrite"];
            /**
             * State
             * @enum {string}
             */
            state: "normal" | "pending" | "firing" | "no_data" | "suppressed" | "disabled";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Version */
            version: number;
        };
        /** RuleWrite */
        RuleWrite: {
            /** Destinations */
            destinations?: string[];
            /**
             * Direction
             * @enum {string}
             */
            direction: "above" | "below";
            /**
             * Enabled
             * @default true
             */
            enabled: boolean;
            /**
             * Minimum Samples
             * @default 1
             */
            minimum_samples: number;
            /**
             * No Data Policy
             * @default hold
             * @enum {string}
             */
            no_data_policy: "hold" | "fire";
            /**
             * Persistence Seconds
             * @default 60
             */
            persistence_seconds: number;
            /** Recovery Threshold */
            recovery_threshold: number;
            /**
             * Severity
             * @default warning
             * @enum {string}
             */
            severity: "info" | "warning" | "error" | "critical";
            /** Signal */
            signal: components["schemas"]["AnalyticsSignal"] | components["schemas"]["OperationalSignal"];
            /** Threshold */
            threshold: number;
            /** Title */
            title: string;
            /**
             * Window Seconds
             * @default 300
             */
            window_seconds: number;
        };
        /** RunDetail */
        RunDetail: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            item: components["schemas"]["RunView"];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
        };
        /** RunPage */
        RunPage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Items */
            items: components["schemas"]["RunView"][];
            /** Next Cursor */
            next_cursor?: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
        };
        /** RunView */
        RunView: {
            /** Counters */
            counters: {
                [key: string]: number | {
                    [key: string]: number;
                };
            };
            /** Events */
            events?: components["schemas"]["EventView"][];
            /** Expectations */
            expectations: {
                [key: string]: number;
            };
            /** Finished At */
            finished_at: string | null;
            /** Heartbeat Expired */
            heartbeat_expired: boolean | null;
            /** Last Activity At */
            last_activity_at: string | null;
            /** Last Heartbeat */
            last_heartbeat: string | null;
            /** Observed Status */
            observed_status: string;
            /** Run Id */
            run_id: string;
            /** Source */
            source: string | null;
            /** Started At */
            started_at: string | null;
            /** State */
            state: string;
            /** Status */
            status: string;
        };
        /** SavedArticleFilters */
        SavedArticleFilters: {
            /** Category Labels */
            category_labels?: string[];
            /** Category Score Max */
            category_score_max?: number | null;
            /** Category Score Min */
            category_score_min?: number | null;
            /** Cohort */
            cohort?: (components["schemas"]["LabelCohort"] | components["schemas"]["ConfidenceCohort"] | components["schemas"]["ModelVersionCohort"] | components["schemas"]["QualityRuleCohort"])[];
            /** From */
            from?: string | null;
            /**
             * Grain
             * @default latest_article
             * @enum {string}
             */
            grain: "latest_article" | "revision" | "receipt";
            /** Has Error */
            has_error?: boolean | null;
            /**
             * Limit
             * @default 50
             */
            limit: number;
            /** Model Version Ids */
            model_version_ids?: string[];
            /** Q */
            q?: string | null;
            /** Quality Flags */
            quality_flags?: string[];
            /** Sentiment Labels */
            sentiment_labels?: string[];
            /** Sentiment Score Max */
            sentiment_score_max?: number | null;
            /** Sentiment Score Min */
            sentiment_score_min?: number | null;
            /**
             * Sort
             * @default -scraped_at
             * @enum {string}
             */
            sort: "scraped_at" | "-scraped_at" | "published_at" | "-published_at" | "received_at" | "-received_at" | "title" | "-title" | "source" | "-source" | "sentiment_score" | "-sentiment_score" | "category_score" | "-category_score";
            /** Sources */
            sources?: string[];
            /**
             * Time Basis
             * @default scraped
             * @enum {string}
             */
            time_basis: "scraped" | "published" | "received";
            /** To */
            to?: string | null;
        };
        /** ScheduleItem */
        ScheduleItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error Code */
            error_code: string | null;
            /** Id */
            id: string;
            job_type: components["schemas"]["JobKind"];
            /** Next Run At */
            next_run_at: string | null;
            /** Owner Id */
            owner_id: string;
            /** Paused */
            paused: boolean;
            /** Report Id */
            report_id: string | null;
            /** Report Title */
            report_title: string | null;
            /** Schedule */
            schedule: {
                [key: string]: unknown;
            };
            /** Timezone */
            timezone: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ScheduleList */
        ScheduleList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["ScheduleItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Policy */
            policy: string;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** ScheduleRequest */
        ScheduleRequest: {
            /** Hour */
            hour: number;
            /** Minute */
            minute: number;
            /** Report Id */
            report_id: string;
            /** Timezone */
            timezone: string;
        };
        /** SessionResponse */
        SessionResponse: {
            /** Csrf Token */
            csrf_token: string;
            /** Request Id */
            request_id: string;
        };
        /** SilenceItem */
        SilenceItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Ends At
             * Format: date-time
             */
            ends_at: string;
            /** Id */
            id: string;
            /** Owner Id */
            owner_id: string;
            /** Reason */
            reason: string;
            /** Revoked At */
            revoked_at: string | null;
            /** Rule Id */
            rule_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** SilenceWrite */
        SilenceWrite: {
            /**
             * Ends At
             * Format: date-time
             */
            ends_at: string;
            /** Reason */
            reason: string;
            /** Rule Id */
            rule_id: string;
        };
        /** SinkView */
        SinkView: {
            /** Attempt */
            attempt: number;
            /** Completed At */
            completed_at: string | null;
            /** Error Code */
            error_code: string | null;
            /** Rows */
            rows: number | null;
            /** Sink */
            sink: string;
            /** Status */
            status: string;
        };
        /** SnapshotCoverage */
        SnapshotCoverage: {
            /** Article Bodies */
            article_bodies: string;
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /**
             * Complete Through
             * Format: date-time
             */
            complete_through: string;
            /** Complete Through Scope */
            complete_through_scope: string;
            /** Detail Rows */
            detail_rows: string;
            /** Dimensions */
            dimensions: string;
            /**
             * Expiry Cutoff
             * Format: date-time
             */
            expiry_cutoff: string;
            /** Filters */
            filters: string;
            /** Late Observations */
            late_observations: string;
            /** Model Cohort */
            model_cohort: string;
            /** Observed At */
            observed_at: string | null;
            /** Parity Verified */
            parity_verified: boolean;
            /** Raw Payload */
            raw_payload: string;
            /**
             * Semantics
             * @constant
             */
            semantics: "snapshot";
            /** Source Coverage */
            source_coverage: string;
        };
        /** SnapshotHistory */
        SnapshotHistory: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["HistoryScope"];
            /** Items */
            items: components["schemas"]["CountSnapshot"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
        };
        /** SourceDirectory */
        SourceDirectory: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Items */
            items: components["schemas"]["SourceDirectoryItem"][];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Truncated */
            truncated: boolean;
            /** Warnings */
            warnings: string[];
        };
        /** SourceDirectoryItem */
        SourceDirectoryItem: {
            /** Configured */
            configured: boolean;
            latest_run: components["schemas"]["RunView"] | null;
            /** Source Id */
            source_id: string;
        };
        /** SourceInterval */
        SourceInterval: {
            /** End Minute */
            end_minute: number;
            /** Start Minute */
            start_minute: number;
            /**
             * Weekday
             * @description Monday is 0
             */
            weekday: number;
        };
        /** SourceSchedule */
        SourceSchedule: {
            /** Intervals */
            intervals?: components["schemas"]["SourceInterval"][];
            /**
             * Paused
             * @default false
             */
            paused: boolean;
            /**
             * Timezone
             * @default UTC
             */
            timezone: string;
        };
        /** SourceSetting */
        SourceSetting: {
            expected_schedule: components["schemas"]["SourceSchedule"] | null;
            /** Freshness Threshold */
            freshness_threshold: number | null;
            /** Source Id */
            source_id: string;
            /** Version */
            version: number;
        };
        /** SourceSettings */
        SourceSettings: {
            /** Items */
            items: components["schemas"]["SourceSetting"][];
            /** Request Id */
            request_id: string;
        };
        /** SourceWrite */
        SourceWrite: {
            expected_schedule: components["schemas"]["SourceSchedule"];
            /** Freshness Threshold */
            freshness_threshold: number;
            /** Reason */
            reason: string;
            /** Version */
            version: number;
        };
        /** StageView */
        StageView: {
            /** Id */
            id: string;
            /** Observed At */
            observed_at: string | null;
            /** State */
            state: string;
        };
        /** StorageItem */
        StorageItem: {
            /** Detail */
            detail: string | null;
            /** Id */
            id: string;
            /** Name */
            name: string;
            /** Observed At */
            observed_at: string | null;
            /** Reachability */
            reachability: string | null;
            /** State */
            state: string;
            /** Unit */
            unit: string | null;
            /** Value */
            value: number | null;
        };
        /** StoragePage */
        StoragePage: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Items */
            items: components["schemas"]["StorageItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
        };
        /** ThemeChange */
        ThemeChange: {
            /**
             * Theme
             * @enum {string}
             */
            theme: "system" | "light" | "dark";
        };
        /** TimeBucketing */
        TimeBucketing: {
            /**
             * Alignment
             * @default UTC
             * @constant
             */
            alignment: "UTC";
            /**
             * Boundaries
             * @default lower_inclusive_upper_exclusive
             * @constant
             */
            boundaries: "lower_inclusive_upper_exclusive";
            /**
             * Day Seconds
             * @default 86400
             * @constant
             */
            day_seconds: 86400;
            /**
             * Definition
             * @default Fixed UTC intervals; a day is 24 hours, not a local calendar day.
             */
            definition: string;
            /**
             * Empty Buckets
             * @default omitted
             * @constant
             */
            empty_buckets: "omitted";
            /**
             * Hour Seconds
             * @default 3600
             * @constant
             */
            hour_seconds: 3600;
            /**
             * Timezone Role
             * @default display_labels_only
             * @constant
             */
            timezone_role: "display_labels_only";
        };
        /** TrainingRunItem */
        TrainingRunItem: {
            /** Dataset */
            dataset: {
                [key: string]: unknown;
            };
            /** Id */
            id: string;
            /** Metrics */
            metrics: {
                [key: string]: unknown;
            };
            /** Model Version Id */
            model_version_id: string;
            /** Parameters */
            parameters: {
                [key: string]: unknown;
            };
            /** Provenance */
            provenance: {
                [key: string]: unknown;
            };
            /** Series */
            series: {
                [key: string]: unknown;
            }[];
        };
        /** TrainingRunsResponse */
        TrainingRunsResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            coverage: components["schemas"]["DatasetCoverage"];
            /** Items */
            items: components["schemas"]["TrainingRunItem"][];
            /** Observed At */
            observed_at: string | null;
            /** Request Id */
            request_id: string;
            /** Truncated */
            truncated: boolean;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @constant
             */
            watermark_scope: "database";
        };
        /** Trigger */
        Trigger: {
            evidence: components["schemas"]["Evidence"];
            rule: components["schemas"]["RuleWrite"];
        };
        /** UserChange */
        UserChange: {
            /** Disabled */
            disabled: boolean;
            observed: components["schemas"]["AccountAccess"];
            /** Reason */
            reason: string;
            /**
             * Role
             * @enum {string}
             */
            role: "viewer" | "analyst" | "operator" | "admin";
        };
        /** UserCreate */
        UserCreate: {
            /** Email */
            email: string;
            /**
             * Initial Password
             * Format: password
             */
            initial_password: string;
            /** Reason */
            reason: string;
            /**
             * Role
             * @enum {string}
             */
            role: "viewer" | "analyst" | "operator" | "admin";
        };
        /** UserList */
        UserList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["UserSetting"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** UserResponse */
        UserResponse: {
            /** Email */
            email: string;
            /** Id */
            id: string;
            /** Role */
            role: string;
        };
        /** UserSetting */
        UserSetting: {
            /** Bootstrap Pending */
            bootstrap_pending: boolean;
            /** Disabled */
            disabled: boolean;
            /** Email */
            email: string;
            /** Id */
            id: string;
            /**
             * Role
             * @enum {string}
             */
            role: "viewer" | "analyst" | "operator" | "admin";
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
        /** ViewItem */
        ViewItem: {
            /** Column Spec */
            column_spec?: components["schemas"]["ColumnPreference"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            filter_spec?: components["schemas"]["SavedArticleFilters"];
            /** Id */
            id: string;
            /** Owner Id */
            owner_id: string;
            /** Title */
            title: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Version */
            version: number;
            /**
             * Visibility
             * @default private
             * @enum {string}
             */
            visibility: "private" | "shared";
        };
        /** ViewList */
        ViewList: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Has More */
            has_more: boolean;
            /** Items */
            items: components["schemas"]["ViewItem"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Refresh Required */
            refresh_required: boolean;
            /** Request Id */
            request_id: string;
            /** Warnings */
            warnings: string[];
            /** Watermark */
            watermark: string;
            /**
             * Watermark Scope
             * @default database
             * @constant
             */
            watermark_scope: "database";
        };
        /** ViewResponse */
        ViewResponse: {
            item: components["schemas"]["ViewItem"];
            /** Request Id */
            request_id: string;
        };
        /** ViewWrite */
        ViewWrite: {
            /** Column Spec */
            column_spec?: components["schemas"]["ColumnPreference"][];
            filter_spec?: components["schemas"]["SavedArticleFilters"];
            /** Title */
            title: string;
            /**
             * Visibility
             * @default private
             * @enum {string}
             */
            visibility: "private" | "shared";
        };
        /** WidgetConfig */
        WidgetConfig: {
            /**
             * Chart
             * @default bar
             * @enum {string}
             */
            chart: "bar" | "line" | "stacked_bar" | "time_heatmap" | "table" | "metric";
            /**
             * Drilldown
             * @default exact_when_supported
             * @constant
             */
            drilldown: "exact_when_supported";
            /**
             * Show Table
             * @default true
             */
            show_table: boolean;
        };
        /** WidgetLayout */
        WidgetLayout: {
            /**
             * Height
             * @default 4
             */
            height: number;
            /**
             * Width
             * @default 6
             */
            width: number;
            /**
             * X
             * @default 0
             */
            x: number;
            /**
             * Y
             * @default 0
             */
            y: number;
        };
        /** WorkerIdentity */
        WorkerIdentity: {
            /** Worker Id */
            worker_id: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    list_alert_rules_api_v1_alert_rules_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertPage_RuleItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_alert_rule_api_v1_alert_rules_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_RuleItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    alert_catalog_api_v1_alert_rules_catalog_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertCatalog"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    preview_alert_rule_api_v1_alert_rules_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreviewResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    read_alert_rule_api_v1_alert_rules__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_RuleItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    edit_alert_rule_api_v1_alert_rules__id__put: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_RuleItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    get_catalog_api_v1_analytics_catalog_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CatalogResponse"];
                };
            };
        };
    };
    query_api_v1_analytics_query_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnalyticsQuery"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalyticsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    annotations_api_v1_annotations_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                target_type?: ("article" | "run" | "time_window" | "incident") | null;
                target_id?: string | null;
                window_from?: string | null;
                window_to?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationList"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_annotation_api_v1_annotations_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnnotationWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    annotation_api_v1_annotations__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    edit_annotation_api_v1_annotations__id__put: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnnotationWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    delete_annotation_api_v1_annotations__id__delete: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeleteResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    articles_api_v1_articles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ArticleListResponse"];
                };
            };
        };
    };
    detail_api_v1_articles__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ArticleDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lineage_api_v1_articles__id__lineage_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ArticleListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revisions_api_v1_articles__id__revisions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ArticleListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    artifact_info_api_v1_artifacts__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_artifact_api_v1_artifacts__id__download_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_page_api_v1_audit_get: {
        parameters: {
            query?: {
                actor_id?: string | null;
                action?: string | null;
                target?: string | null;
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditPage"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    login_api_v1_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logout_api_v1_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LogoutResponse"];
                };
            };
        };
    };
    finish_oidc_api_v1_auth_oidc_callback_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            303: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    start_oidc_api_v1_auth_oidc_start_get: {
        parameters: {
            query?: {
                return_to?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            303: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    batch_api_v1_batches__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    capabilities_api_v1_capabilities_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    dashboards_api_v1_dashboards_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DashboardList"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_dashboard_api_v1_dashboards_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DashboardWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DashboardResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    dashboard_api_v1_dashboards__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DashboardResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    edit_dashboard_api_v1_dashboards__id__put: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DashboardWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DashboardResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    delete_dashboard_api_v1_dashboards__id__delete: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeleteResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    clone_api_v1_dashboards__id__clone_post: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DashboardResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    publish_api_v1_dashboards__id__publish_post: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DashboardResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    history_api_v1_dashboards__id__revisions_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RevisionList"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    events_api_v1_events_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EventPage"];
                };
            };
        };
    };
    create_export_api_v1_exports_post: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    catalog_api_v1_imports_catalog_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Catalog"];
                };
            };
        };
    };
    import_coverage_api_v1_imports_coverage_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ImportHistory"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_incidents_api_v1_incidents_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                rule_id?: string | null;
                state?: ("firing" | "resolved") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertPage_IncidentItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    read_incident_api_v1_incidents__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_IncidentItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    acknowledge_incident_api_v1_incidents__id__ack_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_IncidentItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    incident_deliveries_api_v1_incidents__id__deliveries_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertPage_DeliveryItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    incident_timeline_api_v1_incidents__id__events_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertPage_IncidentEventItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    add_incident_note_api_v1_incidents__id__notes_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NoteWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_IncidentEventItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    list_jobs_api_v1_jobs_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    read_job_api_v1_jobs__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    activity_api_v1_jobs__id__activity_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobActivity"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    cancel_job_api_v1_jobs__id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CancelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    retry_job_api_v1_jobs__id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RetryRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    me_api_v1_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IdentityResponse"];
                };
            };
        };
    };
    catalog_api_v1_models_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelsResponse"];
                };
            };
        };
    };
    detail_api_v1_models__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    drift_api_v1_models__id__drift_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DriftResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    evaluation_api_v1_models__id__evaluation_get: {
        parameters: {
            query: {
                selection: string;
            };
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EvaluationResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_crawls_api_v1_operations_crawls_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrawlPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_crawl_api_v1_operations_crawls_post: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CrawlPayload"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    capabilities_api_v1_operations_crawls_capabilities_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrawlCapability"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    interrupted_crawls_api_v1_operations_crawls_interrupted_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InterruptedCrawls"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    list_schedules_api_v1_operations_crawls_schedules_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrawlSchedulePage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_schedule_api_v1_operations_crawls_schedules_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CrawlSchedule"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrawlScheduleResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    pause_schedule_api_v1_operations_crawls_schedules__id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PauseRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrawlScheduleResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    resolve_interrupted_api_v1_operations_crawls__id__resolve_interrupted_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CrawlResolution"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_import_api_v1_operations_imports_post: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ImportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    metrics_api_v1_operations_metrics__name__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                name: "pipeline_status" | "spark_backlog" | "analytics_lag" | "model_latency" | "model_serving";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MetricsView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_api_v1_operations_replay_preview_post: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreviewRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReplayPreview"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_api_v1_operations_replays_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConfirmRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    outcomes_api_v1_operations_replays__id__items_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReplayOutcomes"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_retention_api_v1_operations_retention_post: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RetentionPayload"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    overview_api_v1_overview_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OverviewView"];
                };
            };
        };
    };
    quality_api_v1_quality_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QualityResponse"];
                };
            };
        };
    };
    quarantine_api_v1_quality_quarantine__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuarantineResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_reports_api_v1_reports_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReportList"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_report_api_v1_reports_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    list_report_jobs_api_v1_reports_jobs_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReportJobsList"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    snapshot_api_v1_reports_snapshots__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReportSnapshotResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    run_report_api_v1_reports__id__run_post: {
        parameters: {
            query?: never;
            header: {
                "Idempotency-Key": string;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    snapshots_api_v1_retention_snapshots_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SnapshotHistory"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    history_api_v1_reviews_get: {
        parameters: {
            query: {
                revision_id: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewHistoryResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    write_api_v1_reviews_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_api_v1_runs__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_schedules_api_v1_schedules_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleList"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_schedule_api_v1_schedules_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScheduleRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    pause_schedule_api_v1_schedules__id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PauseRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    integrations_api_v1_settings_integrations_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IntegrationStatus"];
                };
            };
        };
    };
    preferences_api_v1_settings_preferences_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Preferences"];
                };
            };
        };
    };
    save_preferences_api_v1_settings_preferences_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Preferences"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Preferences"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_theme_api_v1_settings_preferences_theme_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ThemeChange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ThemeChange"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retention_api_v1_settings_retention_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PolicyResponse"];
                };
            };
        };
    };
    save_retention_api_v1_settings_retention_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RetentionWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PolicyResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sources_api_v1_settings_sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceSettings"];
                };
            };
        };
    };
    save_source_api_v1_settings_sources__source_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourceWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceSetting"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_users_api_v1_settings_users_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserList"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_user_api_v1_settings_users_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserSetting"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    change_user_api_v1_settings_users__ident__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ident: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserChange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserSetting"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_silences_api_v1_silences_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                rule_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertPage_SilenceItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_silence_api_v1_silences_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SilenceWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_SilenceItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    revoke_silence_api_v1_silences__id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertResponse_SilenceItem_"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    sources_api_v1_sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunPage"];
                };
            };
        };
    };
    source_directory_api_v1_sources_directory_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceDirectory"];
                };
            };
        };
    };
    storage_api_v1_storage_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StoragePage"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    batches_api_v1_streaming_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchPage"];
                };
            };
        };
    };
    training_api_v1_training_runs_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrainingRunsResponse"];
                };
            };
        };
    };
    views_api_v1_views_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ViewList"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    create_view_api_v1_views_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ViewWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ViewResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    view_api_v1_views__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ViewResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    edit_view_api_v1_views__id__put: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ViewWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ViewResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    delete_view_api_v1_views__id__delete: {
        parameters: {
            query?: never;
            header?: {
                "if-match"?: string | null;
            };
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeleteResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
        };
    };
    claim_internal_v1_crawl_jobs_claim_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkerIdentity"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ClaimResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    complete_internal_v1_crawl_jobs__id__complete_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Completion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompletionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    heartbeat_internal_v1_crawl_jobs__id__heartbeat_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Heartbeat"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HeartbeatResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProblemBody"];
                };
            };
        };
    };
    ready_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
}
