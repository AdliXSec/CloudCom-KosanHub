// KosanHub (K12) - CI/CD Jenkins, MULTI-PLATFORM (agent Linux atau Windows).
// Checkout -> Test -> Build Image -> Push Image -> Deploy -> Smoke Test
//
// Satu Jenkinsfile untuk dua OS: setiap langkah memanggil isUnix().
//   - Linux   : sh + bash (butuh docker, docker compose, curl, jq di mesin Jenkins)
//   - Windows : bat + PowerShell (butuh Docker Desktop; Jenkins service Log On = akun Windows)
//
// Credential di Jenkins (Manage Jenkins > Credentials), TIDAK ada rahasia di file ini:
//   dockerhub-credentials : Username with password (username Docker Hub + personal access token)
//   kosanhub-env          : Secret file (isi = salinan .env produksi, lihat .env.example)
//
// Nama image diambil otomatis dari username di credential 'dockerhub-credentials':
//   <username-dockerhub>/kosanhub. Jadi Jenkins milik anggota mana pun bisa push ke akunnya
//   sendiri tanpa mengubah file ini.

// ---------- Helper ----------

// Jalankan perintah sesuai OS agent.
def run(String unixCmd, String windowsCmd) {
    if (isUnix()) {
        sh unixCmd
    } else {
        bat windowsCmd
    }
}

// Smoke Test versi Linux (bash + curl + jq).
def smokeTestLinux() {
    return '''#!/usr/bin/env bash
        set -eu
        # Ambil login admin dari secret file; tidak pernah di-echo.
        get() { grep -E "^$1=" "$ENV_FILE" | head -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'; }
        ADMIN_EMAIL="$(get ADMIN_EMAIL)"; ADMIN_PASSWORD="$(get ADMIN_PASSWORD)"; PORT="$(get APP_PORT)"
        PORT="${PORT:-8000}"
        [ -n "$ADMIN_EMAIL" ] && [ -n "$ADMIN_PASSWORD" ] || { echo "ADMIN_EMAIL/ADMIN_PASSWORD kosong di kosanhub-env"; exit 1; }
        BASE="http://localhost:${PORT}"
        api() { curl -sS -u "${ADMIN_EMAIL}:${ADMIN_PASSWORD}" "$@"; }

        echo "== 1. /health"
        code=0
        for i in $(seq 1 30); do
            code="$(curl -s -o /dev/null -w '%{http_code}' "$BASE/health" || true)"
            [ "$code" = 200 ] && break
            sleep 1
        done
        [ "$code" = 200 ] || { echo "/health = $code"; exit 1; }
        echo "OK (200)"

        echo "== 2. API + auth"
        code="$(api -o /dev/null -w '%{http_code}' "$BASE/api/jobs")"
        [ "$code" = 200 ] || { echo "GET /api/jobs = $code (login admin gagal?)"; exit 1; }
        echo "OK (200)"

        echo "== 3. Job tagihan diproses worker"
        JOB_ID="$(api -X POST -H 'Content-Type: application/json' -d '{}' "$BASE/api/jobs/generate-bills" | jq -r '.id')"
        echo "job id = $JOB_ID"
        status=""
        for i in $(seq 1 30); do
            status="$(api "$BASE/api/jobs/${JOB_ID}" | jq -r '.status')"
            echo "  status = $status"
            case "$status" in COMPLETED|FAILED) break ;; esac
            sleep 2
        done
        [ "$status" = COMPLETED ] || { echo "Worker tidak menyelesaikan job (status=$status)"; exit 1; }
        echo "OK: worker memproses job"
    '''
}

// Smoke Test versi Windows (PowerShell, tanpa bash/jq).
def smokeTestWindows() {
    return '''
        $ErrorActionPreference = 'Stop'

        # Ambil login admin dari secret file; tidak pernah di-echo.
        function Get-EnvValue([string]$Name) {
            $line = Get-Content -LiteralPath $env:ENV_FILE |
                Where-Object { $_ -match "^$Name=" } | Select-Object -First 1
            if (-not $line) { return '' }
            return ($line.Substring($Name.Length + 1)).Trim().Trim('"')
        }
        $email = Get-EnvValue 'ADMIN_EMAIL'
        $pass  = Get-EnvValue 'ADMIN_PASSWORD'
        $port  = Get-EnvValue 'APP_PORT'
        if (-not $port) { $port = '8000' }
        if (-not $email -or -not $pass) {
            Write-Host 'ADMIN_EMAIL/ADMIN_PASSWORD kosong di kosanhub-env'; exit 1
        }
        $base  = "http://localhost:$port"
        $token = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("${email}:${pass}"))
        $auth  = @{ Authorization = "Basic $token" }

        function Get-StatusCode([string]$Uri, [hashtable]$Headers = @{}) {
            try {
                return [int](Invoke-WebRequest -Uri $Uri -Headers $Headers -UseBasicParsing -TimeoutSec 10).StatusCode
            } catch {
                if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
                return 0
            }
        }

        Write-Host '== 1. /health'
        $code = 0
        for ($i = 1; $i -le 30; $i++) {
            $code = Get-StatusCode "$base/health"
            if ($code -eq 200) { break }
            Start-Sleep -Seconds 1
        }
        if ($code -ne 200) { Write-Host "/health = $code"; exit 1 }
        Write-Host 'OK (200)'

        Write-Host '== 2. API + auth'
        $code = Get-StatusCode "$base/api/jobs" $auth
        if ($code -ne 200) { Write-Host "GET /api/jobs = $code (login admin gagal?)"; exit 1 }
        Write-Host 'OK (200)'

        Write-Host '== 3. Job tagihan diproses worker'
        $job = Invoke-RestMethod -Method Post -Uri "$base/api/jobs/generate-bills" `
            -Headers $auth -ContentType 'application/json' -Body '{}'
        $jobId = $job.id
        Write-Host "job id = $jobId"
        $status = ''
        for ($i = 1; $i -le 30; $i++) {
            $status = (Invoke-RestMethod -Uri "$base/api/jobs/$jobId" -Headers $auth).status
            Write-Host "  status = $status"
            if ($status -eq 'COMPLETED' -or $status -eq 'FAILED') { break }
            Start-Sleep -Seconds 2
        }
        if ($status -ne 'COMPLETED') { Write-Host "Worker tidak menyelesaikan job (status=$status)"; exit 1 }
        Write-Host 'OK: worker memproses job'
    '''
}

// ---------- Pipeline ----------

pipeline {
    agent any

    options {
        // Checkout hanya di stage 'Checkout' (di dalam node), jadi kalau gagal,
        // blok post tetap punya workspace dan tidak error "hudson.FilePath is missing".
        skipDefaultCheckout()
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    environment {
        COMPOSE_PROJECT_NAME = 'kosanhub'
        // IMAGE dan APP_IMAGE diisi di stage Checkout (dari username Docker Hub).
        // APP_IMAGE menang atas isi --env-file, jadi compose memakai tag build ini.
    }

    stages {
        stage('Checkout') {
            steps {
                script {
                    env.FAILED_STAGE = env.STAGE_NAME
                    env.AGENT_OS = isUnix() ? 'Linux' : 'Windows'
                    withCredentials([usernamePassword(credentialsId: 'dockerhub-credentials',
                                                      usernameVariable: 'DH_USER',
                                                      passwordVariable: 'DH_TOKEN')]) {
                        env.IMAGE = env.DH_USER.toLowerCase() + '/kosanhub'
                    }
                    env.APP_IMAGE = "${env.IMAGE}:${env.BUILD_NUMBER}"
                    echo "Agent OS : ${env.AGENT_OS}"
                    echo "Image    : ${env.APP_IMAGE}"
                }
                checkout scm
                script { run('git log -1 --oneline', 'git log -1 --oneline') }
            }
        }

        // pytest dijalankan di dalam Dockerfile (stage "test"). Test gagal => build gagal
        // => pipeline berhenti dan container yang sedang jalan tidak disentuh.
        stage('Test') {
            steps {
                script {
                    env.FAILED_STAGE = env.STAGE_NAME
                    run('docker build --target test -t "kosanhub-test:${BUILD_NUMBER}" .',
                        'docker build --target test -t kosanhub-test:%BUILD_NUMBER% . || exit /b 1')
                }
            }
        }

        // Layer stage test sudah di-cache, jadi hanya merakit stage production.
        stage('Build Image') {
            steps {
                script {
                    env.FAILED_STAGE = env.STAGE_NAME
                    run('docker build --target production -t "${IMAGE}:${BUILD_NUMBER}" -t "${IMAGE}:latest" .',
                        'docker build --target production -t "%IMAGE%:%BUILD_NUMBER%" -t "%IMAGE%:latest" . || exit /b 1')
                }
            }
        }

        stage('Push Image') {
            steps {
                script {
                    env.FAILED_STAGE = env.STAGE_NAME
                    withCredentials([usernamePassword(credentialsId: 'dockerhub-credentials',
                                                      usernameVariable: 'DH_USER',
                                                      passwordVariable: 'DH_TOKEN')]) {
                        try {
                            run('''
                                    echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin
                                    docker push "${IMAGE}:${BUILD_NUMBER}"
                                    docker push "${IMAGE}:latest"
                                ''',
                                // Windows: tanpa spasi sebelum "|", supaya token tidak ikut spasi.
                                '''
                                    echo %DH_TOKEN%| docker login -u %DH_USER% --password-stdin || exit /b 1
                                    docker push "%IMAGE%:%BUILD_NUMBER%" || exit /b 1
                                    docker push "%IMAGE%:latest" || exit /b 1
                                ''')
                        } finally {
                            run('docker logout >/dev/null 2>&1 || true',
                                'docker logout >nul 2>&1 || exit /b 0')
                        }
                    }
                }
            }
        }

        // Deploy dari image yang baru di-push (bukan build lokal). Volume data TIDAK dihapus.
        stage('Deploy') {
            steps {
                script {
                    env.FAILED_STAGE = env.STAGE_NAME
                    withCredentials([file(credentialsId: 'kosanhub-env', variable: 'ENV_FILE')]) {
                        run('''
                                docker compose --env-file "$ENV_FILE" config -q
                                docker compose --env-file "$ENV_FILE" pull
                                docker compose --env-file "$ENV_FILE" up -d --remove-orphans --wait --wait-timeout 180
                                docker compose --env-file "$ENV_FILE" ps
                            ''',
                            '''
                                docker compose --env-file "%ENV_FILE%" config -q || exit /b 1
                                docker compose --env-file "%ENV_FILE%" pull || exit /b 1
                                docker compose --env-file "%ENV_FILE%" up -d --remove-orphans --wait --wait-timeout 180 || exit /b 1
                                docker compose --env-file "%ENV_FILE%" ps
                            ''')
                    }
                }
            }
        }

        // 1) /health harus 200  2) API menerima login admin
        // 3) K12: picu job tagihan, lalu pastikan container worker menyelesaikannya.
        stage('Smoke Test') {
            steps {
                script {
                    env.FAILED_STAGE = env.STAGE_NAME
                    withCredentials([file(credentialsId: 'kosanhub-env', variable: 'ENV_FILE')]) {
                        if (isUnix()) {
                            sh smokeTestLinux()
                        } else {
                            powershell smokeTestWindows()
                        }
                    }
                }
            }
        }
    }

    // Ringkasan hasil di console log. Hanya metadata build, tidak ada rahasia yang dicetak.
    post {
        success {
            echo """
==================== RINGKASAN: SUCCESS ====================
 Job      : ${env.JOB_NAME} #${env.BUILD_NUMBER}
 Hasil    : SUCCESS (semua stage lolos, termasuk Smoke Test + worker K12)
 Image    : ${env.IMAGE}:${env.BUILD_NUMBER} (juga di-tag :latest, sudah di-push)
 Deploy   : compose project '${env.COMPOSE_PROJECT_NAME}' memakai compose.yaml
 Agent    : ${env.AGENT_OS}
 Durasi   : ${currentBuild.durationString.replace(' and counting', '')}
 Detail   : ${env.BUILD_URL}
============================================================"""
        }
        failure {
            echo """
==================== RINGKASAN: FAILURE ====================
 Job      : ${env.JOB_NAME} #${env.BUILD_NUMBER}
 Hasil    : FAILURE, pipeline berhenti di stage '${env.FAILED_STAGE ?: 'tidak diketahui'}'
 Image    : ${env.IMAGE ?: '-'}:${env.BUILD_NUMBER}
 Agent    : ${env.AGENT_OS ?: '-'}
 Catatan  : bila gagal di Test/Build/Push, container yang sedang berjalan tidak disentuh
 Durasi   : ${currentBuild.durationString.replace(' and counting', '')}
 Detail   : ${env.BUILD_URL}console
============================================================"""
            script {
                try {
                    withCredentials([file(credentialsId: 'kosanhub-env', variable: 'ENV_FILE')]) {
                        run('docker compose --env-file "$ENV_FILE" logs --tail=40 app worker || true',
                            'docker compose --env-file "%ENV_FILE%" logs --tail=40 app worker || exit /b 0')
                    }
                } catch (err) {
                    echo "Log container tidak bisa diambil: ${err.message}"
                }
            }
        }
        aborted {
            echo "RINGKASAN: ABORTED - ${env.JOB_NAME} #${env.BUILD_NUMBER} dihentikan di stage '${env.FAILED_STAGE ?: 'tidak diketahui'}'"
        }
        always {
            script {
                run('docker image rm "kosanhub-test:${BUILD_NUMBER}" >/dev/null 2>&1 || true',
                    'docker image rm kosanhub-test:%BUILD_NUMBER% >nul 2>&1 || exit /b 0')
            }
        }
    }
}
