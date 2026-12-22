# Ansible Recipes

Chinese version: `README.zh-CN.md`

This directory contains executable Ansible recipes. Each recipe is usually a standalone directory with at least:

- `playbook.yml`: the executable playbook
- `README.md`: usage, variables, and examples

## Environment Setup

If you do not want to install Ansible globally, you can use the system `python3` to create a local virtual environment in this directory:

```bash
cd ansible-recipes
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install ansible
```

Verify that the commands are available inside the virtual environment:

```bash
ansible --version
ansible-playbook --version
```

When you come back later, reactivate the environment before running any recipe:

```bash
cd ansible-recipes
source .venv/bin/activate
```

To leave the virtual environment:

```bash
deactivate
```

## Before You Start

Make sure you have:

1. `ansible-playbook` installed
2. A working inventory file such as `inventory.ini`
3. SSH access and the required permissions for the target hosts

The basic invocation pattern is:

```bash
ansible-playbook \
  -i inventory.ini \
  path/to/playbook.yml \
  -e key=value
```

To use a specific SSH key for the connection:

```bash
ansible-playbook \
  -i inventory.ini \
  --private-key ~/.ssh/deploy_key \
  path/to/playbook.yml \
  -e key=value
```

## Kubernetes Root CA Rotation

Run the following sequence from the repository root to rotate only the Kubernetes root CA (`ca.crt` / `ca.key`). ServiceAccount signing keys are rotated in the separate section below.

Use one `RENEWAL_ID` across the whole run. By default the playbooks use `YYYYMMDDHH`; pass an explicit value when the rotation spans multiple hours or when you run more than one rotation within the same hour.

1. Generate and distribute the staged root CA and CA bundle:

   ```bash
   RENEWAL_ID=$(date -u +%Y%m%d%H)

   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/renew-k8s-ca/playbook.yml \
     -e renewal_id=${RENEWAL_ID}
   ```

2. Move the API server and controller manager into the root CA compatibility phase:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/configure-k8s-ca-bundle/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e restart_static_pods=true
   ```

3. Switch future certificate signing to the staged root CA while keeping bundle trust compatible:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/configure-k8s-ca-bundle/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e ca_cert_path=/etc/kubernetes/pki/ca-new-${RENEWAL_ID}.crt \
     -e ca_key_path=/etc/kubernetes/pki/ca-new-${RENEWAL_ID}.key \
     -e restart_static_pods=true
   ```

4. Renew staged control-plane serving, client, and system kubeconfig certificates against the staged root CA:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/renew-k8s-certs/playbook.yml \
     -e renewal_id=${RENEWAL_ID}
   ```

5. Renew kubelet client certificates and keep kubelets trusting the CA bundle during the compatibility phase:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/renew-k8s-kubelet-certs/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e kubelet_trust_mode=bundle
   ```

6. Verify the compatibility phase before waiting for old root CA consumers to leave:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/verify-k8s-root-ca-retirement/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e root_ca_retirement_phase=compat
   ```

   If this reports stale projected ServiceAccount `ca.crt` files on Running workloads, restart or otherwise refresh those workloads and rerun the same verification before archive/promotion. Pods that are already terminating are ignored by the verifier.

7. Archive active root CA files, promote the staged root CA, control-plane leaf certificates, and system kubeconfigs to canonical kubeadm filenames, and switch control-plane manifests to canonical new-only root CA paths:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/archive-renewed-k8s-pki/playbook.yml \
     -e promotion_scope=root \
     -e renewal_id=${RENEWAL_ID} \
     -e restart_static_pods=true
   ```

8. Rewrite system kubeconfigs so they embed only the promoted root CA:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/converge-k8s-kubeconfig-ca/playbook.yml \
     -e restart_static_pods=true
   ```

9. Switch kubelet trust from the CA bundle to the promoted root CA:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/renew-k8s-kubelet-certs/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e kubelet_trust_mode=new \
     -e k8s_ca_source_new_cert=ca.crt \
     -e promote_kubelet_ca=true \
     -e renew_kubelet_client_cert=false \
     -e cleanup_staged_kubelet_ca_after_promotion=true
   ```

10. Verify that old root CA trust has retired from managed cluster surfaces:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/verify-k8s-root-ca-retirement/playbook.yml \
     -e root_ca_retirement_phase=new_only
   ```

11. Verify the control-plane kubeconfigs can still reach the API server:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/verify-system-kubeconfig/playbook.yml
   ```

## Kubernetes ServiceAccount Key Rotation

Run the following sequence to rotate only ServiceAccount signing keys (`sa.key` / `sa.pub`). This does not rotate the Kubernetes root CA.

1. Generate and distribute the staged ServiceAccount key pair:

   ```bash
   RENEWAL_ID=$(date -u +%Y%m%d%H)

   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/renew-service-account-keys/playbook.yml \
     -e renewal_id=${RENEWAL_ID}
   ```

2. Move kube-apiserver into the compatibility phase so it trusts both old and new ServiceAccount public keys while signing remains on the old key:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/configure-service-account-keys/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e restart_static_pods=true
   ```

3. Record the ServiceAccount signer cutover time and switch new token signing to the staged key:

   ```bash
   CUTOVER=$(date -u +%Y-%m-%dT%H:%M:%SZ)

   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/configure-service-account-keys/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e service_account_signing_key_path=/etc/kubernetes/pki/sa-new-${RENEWAL_ID}.key \
     -e service_account_private_key_path=/etc/kubernetes/pki/sa-new-${RENEWAL_ID}.key \
     -e restart_static_pods=true
   ```

4. Restart or wait for workloads that mount projected ServiceAccount tokens, then audit that no pre-cutover tokens remain active:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/audit-service-account-token-retirement/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e sa_key_cutover=${CUTOVER} \
     -e audit_projected_ca_bundle=false
   ```

5. Archive the active ServiceAccount key pair, promote the staged key pair to `sa.pub` and `sa.key`, and converge manifests to new-only ServiceAccount key paths:

   ```bash
   ansible-playbook \
     -i inventory.ini \
     ansible-recipes/activate-service-account-keys/playbook.yml \
     -e renewal_id=${RENEWAL_ID} \
     -e sa_key_cutover=${CUTOVER} \
     -e restart_static_pods=true
   ```

## Available Recipes

### activate-etcd-certs

Path: `ansible-recipes/activate-etcd-certs/playbook.yml`

For recipe-specific details, see `ansible-recipes/activate-etcd-certs/README.md`.

### configure-etcd-ca-bundle

Path: `ansible-recipes/configure-etcd-ca-bundle/playbook.yml`

For recipe-specific details, see `ansible-recipes/configure-etcd-ca-bundle/README.md`.

### configure-front-proxy-ca-bundle

Path: `ansible-recipes/configure-front-proxy-ca-bundle/playbook.yml`

For recipe-specific details, see `ansible-recipes/configure-front-proxy-ca-bundle/README.md`.

### configure-front-proxy-client-certs

Path: `ansible-recipes/configure-front-proxy-client-certs/playbook.yml`

For recipe-specific details, see `ansible-recipes/configure-front-proxy-client-certs/README.md`.

### activate-service-account-keys

Path: `ansible-recipes/activate-service-account-keys/playbook.yml`

For recipe-specific details, see `ansible-recipes/activate-service-account-keys/README.md`.

### configure-service-account-keys

Path: `ansible-recipes/configure-service-account-keys/playbook.yml`

For recipe-specific details, see `ansible-recipes/configure-service-account-keys/README.md`.

### configure-k8s-ca-bundle

Path: `ansible-recipes/configure-k8s-ca-bundle/playbook.yml`

For recipe-specific details, see `ansible-recipes/configure-k8s-ca-bundle/README.md`.

### activate-k8s-ca

Path: `ansible-recipes/activate-k8s-ca/playbook.yml`

For recipe-specific details, see `ansible-recipes/activate-k8s-ca/README.md`.

### audit-service-account-token-retirement

Path: `ansible-recipes/audit-service-account-token-retirement/playbook.yml`

For recipe-specific details, see `ansible-recipes/audit-service-account-token-retirement/README.md`.

### scan-next-js-version

Scans `next-server (<version>)` processes, extracts the Next.js version, and resolves the Kubernetes Pod from the process cgroup when the node CRI runtime is available.

Path: `ansible-recipes/scan-next-js-version/playbook.yml`

For recipe-specific details, see `ansible-recipes/scan-next-js-version/README.md`.

### replace-k8s-configmap-secret

Patches selected ConfigMap or Secret key/value pairs through every kubeconfig file found in a local `kc` directory, with optional resource targets and values per cluster.

Path: `ansible-recipes/replace-k8s-configmap-secret/playbook.yml`

For recipe-specific details, see `ansible-recipes/replace-k8s-configmap-secret/README.md`.

### archive-renewed-k8s-pki

Path: `ansible-recipes/archive-renewed-k8s-pki/playbook.yml`

For recipe-specific details, see `ansible-recipes/archive-renewed-k8s-pki/README.md`.

### configure-kubepods-io-limit

Path: `ansible-recipes/configure-kubepods-io-limit/playbook.yml`

For recipe-specific details, see `ansible-recipes/configure-kubepods-io-limit/README.md`.

### backup-k8s-data

Path: `ansible-recipes/backup-k8s-data/playbook.yml`

For recipe-specific details, see `ansible-recipes/backup-k8s-data/README.md`.

### ensure-etcdctl

Ensures `etcdctl` is available on every master node, either by copying it from a source master or by downloading an upstream etcd release archive when it is missing.

Path: `ansible-recipes/ensure-etcdctl/playbook.yml`

For recipe-specific details, see `ansible-recipes/ensure-etcdctl/README.md`.

### backup-etcd-data

Path: `ansible-recipes/backup-etcd-data/playbook.yml`

For recipe-specific details, see `ansible-recipes/backup-etcd-data/README.md`.

### change-k8s-privilege-group

Path: `ansible-recipes/change-k8s-privilege-group/playbook.yml`

For recipe-specific details, see `ansible-recipes/change-k8s-privilege-group/README.md`.

### upgrade-os-packages

Path: `ansible-recipes/upgrade-os-packages/playbook.yml`

For recipe-specific details, see `ansible-recipes/upgrade-os-packages/README.md`.

### apply-hotfix-kernel-module

Installs a locally built kernel module hotfix into `/lib/modules/<running kernel>/updates/`, runs `depmod`, reloads the module, and reports its `srcversion`. It can also verify whether the loaded module is the hotfix version. Only hosts whose running kernel matches a selected release are changed.

Path: `ansible-recipes/apply-hotfix-kernel-module/playbook.yml`

For recipe-specific details, see `ansible-recipes/apply-hotfix-kernel-module/README.md`.

### safely-copying-files

Path: `ansible-recipes/safely-copying-files/playbook.yml`

For recipe-specific details, see `ansible-recipes/safely-copying-files/README.md`.

### sync-authorized-keys

Synchronizes one SSH authorized-key set to every selected target host.

Path: `ansible-recipes/sync-authorized-keys/playbook.yml`

For recipe-specific details, see `ansible-recipes/sync-authorized-keys/README.md`.

### renew-etcd-ca

Path: `ansible-recipes/renew-etcd-ca/playbook.yml`

For recipe-specific details, see `ansible-recipes/renew-etcd-ca/README.md`.

### renew-service-account-keys

Path: `ansible-recipes/renew-service-account-keys/playbook.yml`

For recipe-specific details, see `ansible-recipes/renew-service-account-keys/README.md`.

### renew-k8s-ca

Path: `ansible-recipes/renew-k8s-ca/playbook.yml`

For recipe-specific details, see `ansible-recipes/renew-k8s-ca/README.md`.

### renew-k8s-certs

Path: `ansible-recipes/renew-k8s-certs/playbook.yml`

For recipe-specific details, see `ansible-recipes/renew-k8s-certs/README.md`.

### renew-k8s-kubelet-certs

Path: `ansible-recipes/renew-k8s-kubelet-certs/playbook.yml`

For recipe-specific details, see `ansible-recipes/renew-k8s-kubelet-certs/README.md`.

### converge-k8s-kubeconfig-ca

Path: `ansible-recipes/converge-k8s-kubeconfig-ca/playbook.yml`

For recipe-specific details, see `ansible-recipes/converge-k8s-kubeconfig-ca/README.md`.

### restart-k8s

Path: `ansible-recipes/restart-k8s/playbook.yml`

For recipe-specific details, see `ansible-recipes/restart-k8s/README.md`.

### verify-system-kubeconfig

Path: `ansible-recipes/verify-system-kubeconfig/playbook.yml`

For recipe-specific details, see `ansible-recipes/verify-system-kubeconfig/README.md`.

### verify-k8s-root-ca-retirement

Path: `ansible-recipes/verify-k8s-root-ca-retirement/playbook.yml`

For recipe-specific details, see `ansible-recipes/verify-k8s-root-ca-retirement/README.md`.

### renew-etcd-files

Path: `ansible-recipes/renew-etcd-files/playbook.yml`

For recipe-specific details, see `ansible-recipes/renew-etcd-files/README.md`.

### rotate-k8s-files

Path: `ansible-recipes/rotate-k8s-files/playbook.yml`

For recipe-specific details, see `ansible-recipes/rotate-k8s-files/README.md`.

### rotate-config-key-values

Replaces selected scalar values in TOML, YAML, or JSON configuration files, including list elements selected by an exact field match.

Path: `ansible-recipes/rotate-config-key-values/playbook.yml`

For recipe-specific details, see `ansible-recipes/rotate-config-key-values/README.md`.

### pin-apt-repo-dns

Resolves the apt repository hostnames used by every target on the control node and pins the selected address for each hostname in `/etc/hosts`.

Path: `ansible-recipes/pin-apt-repo-dns/playbook.yml`

For recipe-specific details, see `ansible-recipes/pin-apt-repo-dns/README.md`.
