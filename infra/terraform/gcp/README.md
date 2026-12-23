# INCEPTIQ on GCP (Terraform)

> **Not applied from this repo yet.** CI validates these files, but nobody has run them end to end in this form, so read the plan closely. The tested way to deploy is one server with Docker: [docs/deployment.md](../../../docs/deployment.md).

One root module for both environments (PRD 06 §6): `iq-dev` and `iq-demo`, each with its own state and `<env>.tfvars`.

| Piece | Resources |
|---|---|
| Site | The Next.js **static export** (`web/out/`) on a Cloud Storage bucket, served by **Cloud CDN** through an external HTTPS load balancer: a managed certificate, an HTTP→HTTPS redirect and security headers |
| API | Cloud Run `iq-<env>-api`. Public only with `public_iam = true` (`allUsers` invoker; the app's auth in 06 §5 is the boundary). Its ingress allows only the load balancer, which routes `/api/*` to it on the site's own domain. |
| Worker | Cloud Run **worker pool** `iq-<env>-worker`: `python -m core.worker`, no HTTP port, MANUAL scaling at one instance with CPU always allocated (ADR 0004 §4). It takes its jobs from Memorystore. |
| Queue | Memorystore for Redis `iq-<env>-queue` (BASIC), private to the VPC and unauthenticated, as Cloud SQL is: `REDIS_URL` on the api and the worker |
| Sandbox | Cloud Run `iq-<env>-sandbox` (ADR 0012 §2): PROTOLAB's code runner on its own subnet with **no NAT**, internal ingress, its own role-less service account, no secret and no database. The worker reaches it at `IQ_SANDBOX_URL` over the VPC. |
| Network | One VPC with two subnets for Direct VPC egress: `run` (api and worker, Cloud NAT on a reserved address) and `sandbox` (no route out). Private Google Access on both. |
| Schema | Cloud Run job `iq-<env>-migrate`: the api image running `alembic upgrade head`. **Nothing migrates at boot**, so run it once after every deploy that ships a migration, before the api serves traffic. |
| Data | Cloud SQL Postgres 17 (pgvector is built in: `CREATE EXTENSION vector`), plus the snapshots bucket (versioned) and the code-index bucket (ADR 0018: no versioning, no soft delete, 30-day lifecycle, encrypted with its own Cloud KMS key, `code-index`, rotated every 90 days) |
| Secrets | Secret Manager: `DATABASE_URL` (generated) and `UI_AUTH_USERS_JSON` (you add it). Claude runs on Vertex, so no provider key is stored: the runtime account's `roles/aiplatform.user` is the credential. |
| Logs | Cloud Logging only. **BigQuery is not deployed**, so there is no `iq_evals` or `iq_logs` dataset and no log sink: `python -m evals.upload_results` has nowhere to upload to. |
| CI | Workload Identity Federation for GitHub, and a CI service account: deploys as the runtime account, publishes the site and uses Vertex |

## First apply (once per environment)

```sh
ENV=dev                                   # or demo
gcloud storage buckets create gs://iq-$ENV-tfstate --project iq-$ENV --location us-central1 --uniform-bucket-level-access
gcloud storage buckets update gs://iq-$ENV-tfstate --versioning
cp terraform.tfvars.example $ENV.tfvars   # set github_repo and this environment's domain

# 1. The registry and the secrets first; the image and secret values must exist before the services start.
terraform init -backend-config=bucket=iq-$ENV-tfstate
terraform apply -var environment=$ENV -var project_id=iq-$ENV -var-file=$ENV.tfvars \
  -target=google_artifact_registry_repository.images -target=google_secret_manager_secret.manual
# 2. Push both images (make images, then docker tag/push to the `registry` output: api and
#    sandbox), and add the secret value:
gcloud secrets versions add iq-$ENV-ui-auth-users-json --project iq-$ENV --data-file=ui-auth-users.json
# 3. Everything else: read the plan, then terraform apply.
make tf-plan ENV=$ENV
# 4. The schema: Cloud SQL is empty until this runs, and the api fails on its first query.
gcloud run jobs execute iq-$ENV-migrate --region $REGION --project iq-$ENV --wait
# 5. DNS (only with a domain): point the A record at the `site_ip` output. The certificate activates once it resolves (15-60 min).
# 6. The site:
make publish-web ENV=$ENV
```

## Without a domain

`domain` is optional. Left unset, **only the backend is deployed**: no load balancer, no
managed certificate, no CDN and no same-origin site. The api takes `INGRESS_TRAFFIC_ALL`
and answers on its own Cloud Run address, which also becomes `IQ_PUBLIC_URL`, so OAuth
callbacks point there. What you lose is the web app: the static export has nowhere
same-origin to be served from, and the app's auth assumes the site and `/api/*` share one
origin (06 §5, no CORS). Set `domain` and the whole load-balancer stack comes back.

## Before the first apply

- **Org policy: `public_iam`, off by default.** The site bucket, the API and the sandbox each need an `allUsers` grant, and an org that enforces domain-restricted sharing (`iam.allowedPolicyMemberDomains`) refuses all three, failing the apply. They are therefore behind `public_iam`, which is `false` unless you know the constraint is not enforced or the project holds an exception. The sandbox's grant is safe only because its ingress is internal: nothing reaches it that didn't come through the VPC.

  In an org that enforces the constraint without an exception, **`public_iam` stays `false` and the load balancer path is unavailable**: a serverless NEG forwards no identity and a backend bucket reads objects anonymously, so both need `allUsers`, and the site cannot be split onto another origin because the web client fetches relative `/api/...` paths (`web/lib/api/fetch.ts`) with CORS off outside local development. In that case, run the one-server deployment instead ([docs/deployment.md](../../../docs/deployment.md)). The other route, if only the sandbox were blocked, is an ID token from `core/sandbox`, which is a code change.
- **`IQ_DB_ALLOWED_NETWORKS` is still unset** (ADR 0013 §4): a database an admin connects must be globally routable until someone sets it on the api and the worker. The `nat_ip` output is the address a business allow-lists on its firewall.
- **A domain per environment,** e.g. a subdomain the org's DNS team delegates.
- **The worker's `IQ_INDEX_RUNNER`** is left unset (ADR 0018 P4), so the worker refuses to boot until someone sets `local` knowingly or builds phase 3's job. With `local`, a sync clones and indexes source in the worker's temporary directory, which on Cloud Run is memory: size the worker for about 1.1 GB of scratch for two syncs at once (`IQ_INDEX_CONCURRENCY=2`, ERPNext-sized repos) plus about 1.2 GB per indexer, or point `TMPDIR` at a sized volume.
- **The code index's key ring** (`code-index`) outlives a `terraform destroy`: GCP never deletes a key ring or a key, and the ring has `prevent_destroy`. Before a destroy, `terraform state rm google_kms_key_ring.index google_kms_crypto_key.index`. Before re-applying after one, with `REGION` the `region` variable (`us-central1` by default):

  ```sh
  KEY=projects/iq-$ENV/locations/$REGION/keyRings/code-index
  terraform import -var environment=$ENV -var project_id=iq-$ENV -var-file=$ENV.tfvars google_kms_key_ring.index $KEY
  terraform import -var environment=$ENV -var project_id=iq-$ENV -var-file=$ENV.tfvars google_kms_crypto_key.index $KEY/cryptoKeys/code-index
  # a version scheduled for destruction: restore it, then enable it
  gcloud kms keys versions restore 1 --key code-index --keyring code-index --location $REGION --project iq-$ENV
  gcloud kms keys versions enable 1 --key code-index --keyring code-index --location $REGION --project iq-$ENV
  # or, once it is destroyed: gcloud kms keys versions create --primary --key code-index --keyring code-index --location $REGION --project iq-$ENV
  ```
- **Later, with the features that need them:**
  - Cloud Scheduler and Cloud Run jobs (nightly refresh);
  - MCP Toolbox on Cloud Run;
  - Cloud KMS for per-org OAuth tokens;
  - the integrations' OAuth client secrets;
  - a CSP header, which needs the export's inline-script hashes;
  - Cloud Armor.

`make tf-validate` runs offline (no credentials). CI runs the same check.
