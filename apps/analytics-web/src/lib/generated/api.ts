export interface paths {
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
        /** DatasetCoverage */
        DatasetCoverage: {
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
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** IdentityResponse */
        IdentityResponse: {
            /** Csrf Token */
            csrf_token: string;
            /** Permissions */
            permissions: string[];
            /** Request Id */
            request_id: string;
            /** Timezone */
            timezone: string;
            user: components["schemas"]["UserResponse"];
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
            /** Analytics Lag */
            analytics_lag?: number | null;
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Backlog */
            backlog?: number | null;
            coverage: components["schemas"]["OperationalCoverage"];
            /** Failures */
            failures: components["schemas"]["EventView"][];
            /**
             * Incidents Available
             * @default false
             * @constant
             */
            incidents_available: false;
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
        /** SessionResponse */
        SessionResponse: {
            /** Csrf Token */
            csrf_token: string;
            /** Request Id */
            request_id: string;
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
        /** StageView */
        StageView: {
            /** Id */
            id: string;
            /** Observed At */
            observed_at: string | null;
            /** State */
            state: string;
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
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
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
    metrics_api_v1_operations_metrics__name__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                name: "pipeline_status" | "spark_backlog" | "analytics_lag" | "model_latency";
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
