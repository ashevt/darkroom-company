# Product repository access

The supervisor can create a private repository per project in a dedicated GitHub organization or initialize an empty private repository allocated by its owner. The repository containing Darkroom Factory remains a separate resource.

## Install a product GitHub App

Install the App on the account that owns the **product** repositories. Grant repository **Contents** and **Pull requests** read and write. Metadata read is implicit. For automatic repository creation, grant repository **Administration** read and write in a dedicated organization that permits repository creation by this installation. The installation must cover newly created repositories. For an existing personal-account repository, add the empty private repository to the installation and use an explicit binding.

Inject these secrets/settings into the private supervisor process or its sealed deployment. The private key is a base64-encoded PEM on a single line. Keep its copy with the operator or secret manager.

| Setting | Value |
| --- | --- |
| `DARKROOM_GITHUB_APP_ID` | Numeric GitHub App ID |
| `DARKROOM_GITHUB_INSTALLATION_ID` | Numeric installation ID on the product account |
| `DARKROOM_GITHUB_APP_PRIVATE_KEY_B64` | Base64-encoded RSA private key for that App |
| `DARKROOM_GITHUB_OWNER` | Organization login for automatic creation, or the owner of explicitly bound repositories |

Darkroom signs a short-lived JWT and exchanges it for an installation token. Each product token requests its immutable repository ID and content/PR permissions. Repository creation requests a separate installation token with administration permission. Tokens stay in process memory and renew five minutes before expiry. GitHub CLI sessions and workspace credentials do not authorize this supervisor. A dedicated machine token may be supplied as `DARKROOM_GITHUB_TOKEN` when using a separately managed credential instead of an App.

## Bind a repository allocated by an owner

Create an empty private repository. Leave the README, license and gitignore unchecked. In `DARKROOM_GITHUB_REPOSITORIES` provide a JSON array with the authorized company ID, project ID, full GitHub name and repository ID. Retrieve the numeric repository ID with `gh api repos/OWNER/REPO --jq .id`. Store the compact JSON in the supervisor environment.

```json
[{"company_id":"COMPANY_ID","project_id":"PROJECT_ID","full_name":"OWNER/PRODUCT_REPO","repository_id":123456789}]
```

The first binding verifies the private repository ID and owner, checks the absence of branches and tags, then commits a project marker. Retries verify the marker before reusing the repository. A changed scope, mismatched ID, or existing content stops setup. After configuring the grant, use **Resources → Check setup** in the intended project. Initialization of a repository for a new project does not migrate existing release history from the local Git pilot.
