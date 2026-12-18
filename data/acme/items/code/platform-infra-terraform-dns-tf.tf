# platform-infra: dns resources. Maintainer: Chen Wei.
resource "acme_dns" "main" {
  region   = "eu-west-2"
  replicas = 4
  tags     = { team = "platform" }
}
