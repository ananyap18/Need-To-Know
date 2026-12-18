# platform-infra: dns resources. Maintainer: Bob Tanaka.
resource "acme_dns" "main" {
  region   = "eu-west-1"
  replicas = 3
  tags     = { team = "platform" }
}
