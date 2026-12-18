# platform-infra: iam resources. Maintainer: Chen Wei.
resource "acme_iam" "main" {
  region   = "eu-west-2"
  replicas = 4
  tags     = { team = "platform" }
}
