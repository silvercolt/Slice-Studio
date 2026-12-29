# Release Slice Studio

The stable release line starts at **1.0.0**. Earlier 9.1.0 Docker Hub uploads predate this scheme. They are outside the GitHub release series. Select an explicit tag from a published release. There is no rolling latest tag.

[VERSION](../VERSION) holds a stable Semantic Versioning number. Increment the patch for compatible fixes, the minor for compatible features and the major for breaking changes. Reset lower numbers to zero on a minor or major bump. Pre-release identifiers and build metadata are unsupported.

## Prepare and validate

1. For subsequent releases run `python3 deploy/release.py bump 1.0.1` with the chosen higher version. Review the updated dashboard, package, Sonar, Compose and README references. Run `python3 deploy/release.py`, test locally and merge the reviewed version change.
2. Wait for Tests, Security, Quality, Containers, Dependencies, Sonar, OWASP and CodeQL to finish successfully on the same main push. A missing, pending, skipped or failed workflow blocks deployment. PR runs do not count.
3. In [Release Slice Studio](https://github.com/silvercolt/Slice-Studio/actions/workflows/release.yml), choose **Run workflow**, select **main**, enter the number without a leading v and leave **Publish** unchecked for a dry run. This checks the selected revision, builds three Linux amd64 images from tracked files and tests them without contacting a printer.

## Publish

Configure the repository Actions secret `DOCKERHUB_TOKEN` with Docker Hub read and write access for silvercolt. The GitHub workflow token needs permission to create tags and releases. Keep credentials out of the checkout.

Run the same workflow with **Publish** selected. It repeats validation and transfers the tested images to the publishing job with a checksum. It verifies the restored images and refuses existing Git or Docker tags. It pushes all three images, checks registry digests and creates a GitHub release such as v1.0.0 targeting the validated SHA. Each image has OCI version and revision labels. The release includes the standalone Compose file, image-digests.txt and checks.md with links to the qualifying runs.

Use the release's image@sha256 reference to pull an exact build. Compare its labels using `docker image inspect IMAGE --format '{{json .Config.Labels}}'`. To roll back, use the previous release's matching Compose file, source checkout and images. Back up working data before switching versions.

Docker Hub and GitHub writes are separate. A failure can leave public tags without a complete release. Inspect the logs and registry digests before recovery. Do not overwrite tags. If provenance cannot be verified, release a new patch version. This workflow does not update a running printer host.
