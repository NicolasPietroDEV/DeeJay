from pathlib import Path


def test_published_port_is_4410():
    dockerfile = Path("Dockerfile").read_text()
    compose = Path("docker-compose.yml").read_text()
    k8s = Path("deploy/k8s.yaml").read_text()
    assert "4410" in dockerfile
    assert "8000" not in dockerfile and "8000" not in compose and "8000" not in k8s
    assert "4410:4410" in compose
    assert "containerPort: 4410" in k8s
    assert "port: 4410" in k8s
    assert "targetPort: 4410" in k8s
    assert "replicas: 1" in k8s
    assert "type: Recreate" in k8s
    assert "claimName: deejay-music" in k8s
    assert "name: deejay-data" in k8s
    assert "fsGroup: 1000" in k8s
    assert "path: /api/health" in k8s


def test_runtime_image_installs_node_and_unpinned_ytdlp():
    dockerfile = Path("Dockerfile").read_text()
    runtime = dockerfile.split("FROM python", 1)[1]
    assert "nodejs" in runtime
    assert "yt-dlp[default]" in runtime
    assert "useradd --uid 1000" in runtime
    assert "4410" in dockerfile
