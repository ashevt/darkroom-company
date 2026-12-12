# Engineering image

Build from this directory on an isolated Linux amd64 builder. Only the recipe and the smoke check enter the build context. The base and published manifest use immutable digests. Rebuilds may pick up Debian security fixes and npm dependency changes. Verify each candidate before selecting its digest in [the lab plan](../pilot.json).

```sh
docker build --platform linux/amd64 -t localhost:8000/engineering:lab .
docker run --rm --network=none --shm-size=256m localhost:8000/engineering:lab check-engineering --browser
```

## Private distribution

On a fresh private registry VM use a loopback writer only during initial publication. Keep the VM private and use an empty volume for each new release. Keep a previous working volume until rollback is no longer necessary. Never run these steps against the factory host. The [exe.dev private registry instructions](https://exe.dev/docs/private-image) explain the image hostname.

```sh
docker volume create darkroom-oci
docker run -d --name staging-registry -p 127.0.0.1:8000:5000 -v darkroom-oci:/var/lib/registry registry:2
docker push localhost:8000/engineering:lab
docker rm -f staging-registry
docker run -d --name darkroom-registry --restart=unless-stopped -p 8000:5000 \
  -v darkroom-oci:/var/lib/registry:ro \
  -v "$PWD/registry.yml:/etc/docker/registry/config.yml:ro" registry:2
curl -fsS -H 'Accept: application/vnd.oci.image.index.v1+json' http://localhost:8000/v2/engineering/manifests/lab
```

Read the Linux amd64 manifest digest from the index. Check that a POST to the upload endpoint returns 405 and the private endpoint refuses anonymous use. The registry stores public tools only. A login, project, personal cache, callback token or SSH identity must never enter a layer.

## Release gate

Use a separate candidate environment in Paperclip. Keep the same scoped secret references, one CPU, 2 GB, the sandbox tag, the exedev user and lease reuse disabled. Set image to the digest from the plan and setupScript to the shell no-op `true`. Leaving it blank selects the provider's default installation. Confirm the lifecycle key can pull the private image. Never substitute a broader key.

1. Run the native environment probe. Test the candidate with the same adapter command as the stock machine. Compare elapsed time and verify cleanup in both cases.
2. Run `check-engineering` on a fresh VM. Under the offline Codex policy verify the form with jsdom. Run `check-engineering --browser` in the separate browser test container. Chromium needs socket operations unavailable inside low-trust Codex. The [smoke check](check.sh) uses the system Chromium. A local container pass alone cannot certify a Paperclip VM.
3. Only after success, update the idle lab environment's image and setup script together. Verify the two role grants with `python -m deploy.paperclip.pilot --stage`. This installer refuses changes to a mismatched environment.
4. For rollback, restore the empty image field and the complete [stock bootstrap](../sandbox-setup.sh), then verify with `--stage --stock`. Neither command starts a model.
