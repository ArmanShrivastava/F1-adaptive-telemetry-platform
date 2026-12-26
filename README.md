adaptive-telemetry-platform/
│
├── src/atp/
│   ├── generator/       # Generate racing telemetry
│   ├── model/           # ML algorithms
│   ├── api/             # REST endpoints
│   ├── worker/          # Streaming consumers
│   └── db/              # Database access
│
├── tests/               # Automated tests
│
├── deploy/              # Local and Kubernetes deployments
│
├── gpu/                 # NVIDIA and scheduling labs
│
├── ml/                  # MLOps pipelines
│
├── infrastructure/      # Terraform and Azure
│
├── observability/       # Metrics, dashboards, alerts
│
├── docs/                # Architecture and runbooks
│
└── .github/workflows/   # CI/CD automation




River is a Python machine-learning library designed for online learning (incremental machine learning).
Unlike traditional ML workflows that often train a model on a complete dataset, River allows a model to learn continuously as new data arrives, one observation at a time.Designed for streaming workflows
This makes it especially useful for our Adaptive Telemetry AI Cloud project, where racing telemetry will eventually arrive continuously through Kafka/Redpanda.