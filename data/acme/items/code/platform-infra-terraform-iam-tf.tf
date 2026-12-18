# platform-infra: iam resources. Maintainer: Gabriel Souza.
resource "acme_iam" "main" {
  region   = "eu-west-1"
  replicas = 2
  tags     = { team = "platform" }
}
