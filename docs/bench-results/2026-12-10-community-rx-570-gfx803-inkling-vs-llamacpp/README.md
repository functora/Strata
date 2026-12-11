# Community benchmark: AMD Radeon RX 570 (gfx803), Inkling-2-Mini against llama.cpp

**Strata (GSQ-RCO IQ3_S) decodes at 7.10 tok/s**, llama.cpp (CPU, GSQ-RCO IQ3_S) at 1.89 tok/s (3.8x slower), llama.cpp (Vulkan, GSQ-RCO IQ3_S) at 1.80 tok/s (3.9x slower). **Strata (OBLITERATED IQ4_NL) decodes at 8.80 tok/s**, llama.cpp (CPU, OBLITERATED IQ4_NL) at 1.82 tok/s (4.8x slower), llama.cpp (Vulkan, OBLITERATED IQ4_NL) at 1.69 tok/s (5.2x slower).

The same model file, the same settings and the same prompt on every engine: Strata's own HIP engine, llama.cpp's CPU backend and llama.cpp's Vulkan backend.

Each model file ran through its own group of three engines; the groups are named in the tables below.

## Hardware and software

- GPU: AMD Radeon RX 570; 4096 MiB VRAM.
- CPU: AMD Ryzen 5 3600 6-Core Processor; 12 threads.
- RAM: 47.0 GiB.
- OS: Linux; kernel 6.18.55.
- Driver: the amdgpu kernel driver (the card's own); the Vulkan backend of llama.cpp used Mesa's RADV.
- Strata: the source tree this report was made from (commit 5f6fdd75d147); engine 0.1.75.2, compiled from source for gfx803 (ROCm 5.7).
- llama.cpp: version: 1.1.0-dev (build 12939, commit unknown) (the pinned upstream build), the CPU backend and the Vulkan backend.
- The model files:
  - `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (GSQ-RCO IQ3_S): 11425259648 bytes, sha256 `8a3515374c3cd9b65a1677b17e805bb1e32df8e98756e5f0d2fe1837d62aa4cb`.
  - `Inkling-2-Mini-OBLITERATED-v2e-IQ4_NL.gguf` (OBLITERATED IQ4_NL): 15304954240 bytes, sha256 `94bc6170c525c67a679c49b01c596b3474ed2ebb1f5779ae1b70c0d74cf7ae84`.

## Model and configuration

- Context 32768 tokens, one request at a time, 12 threads, greedy (temperature 0), thinking off.
- The same prompt text for every engine: the Strata server's own renderer wrote it, and the two llama.cpp arms read that text as a raw completion (llama.cpp's Inkling chat parser drops the answer when the prompt already opened the text turn).
- The Strata arm of GSQ-RCO IQ3_S: placement: 0.00 GiB of the experts in the card, 12.69 GiB of the experts in the RAM (the Terminal's own plan for this card and this machine's RAM).
- The Strata arm of OBLITERATED IQ4_NL: placement: 0.00 GiB of the experts in the card, 13.92 GiB of the experts in the RAM (the Terminal's own plan for this card and this machine's RAM).
- The llama.cpp arms: the same file, `-ngl 0` on the CPU and no `-ngl` on Vulkan, so llama.cpp's own `--fit` decided what fits on the card.

## Method

- Every round starts every engine fresh (the model is too big to keep two loaded), the arm order rotates, and the next arm waits until the card's memory is back to what it was.
- The rates are the engines' own timings (prompt and decode tok/s); the latencies are the client's clock.
- The cells: the short questions (38 tokens of prompt), a 4016-token prompt and a 15786-token prompt.
- The long prompts are the benchmark's own word list, repeated to the length asked for: they measure the prompt path, not the model's reading.
- The answer cap: 256 tokens for the long cells, 100 for the short ones.

## Results

| arm | cell | n | failed | prompt tok/s | decode tok/s (median) | TTFT s | first answer s | total s | output tokens |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| llama.cpp (CPU, GSQ-RCO IQ3_S) | short | 9 | 0 | 2.16 | 1.89 | 14.99 | 14.99 | 67.24 | 100.00 |
| llama.cpp (CPU, GSQ-RCO IQ3_S) | 4k | 1 | 0 | 2.01 | 1.55 | 1998.38 | 1998.38 | 2108.57 | 172.00 |
| llama.cpp (CPU, GSQ-RCO IQ3_S) | 16k | 1 | 0 | 1.89 | 1.22 | 8371.09 | 8371.09 | 8512.10 | 173.00 |
| llama.cpp (CPU, OBLITERATED IQ4_NL) | short | 9 | 0 | 2.16 | 1.82 | 15.28 | 15.28 | 69.77 | 100.00 |
| llama.cpp (CPU, OBLITERATED IQ4_NL) | 4k | 1 | 0 | 2.04 | 1.51 | 1972.05 | 1972.05 | 2103.96 | 200.00 |
| llama.cpp (CPU, OBLITERATED IQ4_NL) | 16k | 1 | 0 | 1.86 | 1.10 | 8486.79 | 8486.79 | 8659.95 | 192.00 |
| llama.cpp (Vulkan, GSQ-RCO IQ3_S) | short | 9 | 0 | 2.00 | 1.80 | 15.78 | 15.78 | 72.45 | 100.00 |
| llama.cpp (Vulkan, GSQ-RCO IQ3_S) | 4k | 1 | 0 | 9.79 | 1.62 | 410.23 | 410.23 | 510.59 | 164.00 |
| llama.cpp (Vulkan, GSQ-RCO IQ3_S) | 16k | 1 | 0 | 9.43 | 1.21 | 1673.61 | 1673.61 | 1829.95 | 190.00 |
| llama.cpp (Vulkan, OBLITERATED IQ4_NL) | short | 9 | 0 | 1.97 | 1.69 | 16.26 | 16.26 | 75.18 | 100.00 |
| llama.cpp (Vulkan, OBLITERATED IQ4_NL) | 4k | 1 | 0 | 7.54 | 1.52 | 532.69 | 532.69 | 625.92 | 143.00 |
| llama.cpp (Vulkan, OBLITERATED IQ4_NL) | 16k | 1 | 0 | 7.36 | 1.16 | 2144.40 | 2144.40 | 2303.76 | 186.00 |
| Strata (GSQ-RCO IQ3_S) | short | 9 | 0 | 3.90 | 7.10 | 8.36 | 8.36 | 22.39 | 100.00 |
| Strata (GSQ-RCO IQ3_S) | 4k | 1 | 0 | 32.50 | 6.90 | 123.88 | 123.88 | 147.22 | 162.00 |
| Strata (GSQ-RCO IQ3_S) | 16k | 1 | 0 | 32.90 | 6.60 | 479.61 | 479.61 | 508.91 | 193.00 |
| Strata (OBLITERATED IQ4_NL) | short | 9 | 0 | 2.90 | 8.80 | 11.28 | 11.28 | 22.61 | 100.00 |
| Strata (OBLITERATED IQ4_NL) | 4k | 1 | 0 | 18.70 | 7.50 | 214.63 | 214.63 | 237.61 | 172.00 |
| Strata (OBLITERATED IQ4_NL) | 16k | 1 | 0 | 18.60 | 6.50 | 849.30 | 849.30 | 870.43 | 137.00 |

### The card and the host, per arm

| arm | requests | model load s | peak VRAM MiB | peak RSS GiB | system used GiB |
|---|---:|---:|---:|---:|---:|
| llama.cpp (CPU, GSQ-RCO IQ3_S) | 11 | 6.0 | 188 | 12.56 | 6.85 |
| llama.cpp (CPU, OBLITERATED IQ4_NL) | 11 | 10.0 | 164 | 16.17 | 6.79 |
| llama.cpp (Vulkan, GSQ-RCO IQ3_S) | 11 | 30.1 | 3958 | 12.41 | 9.05 |
| llama.cpp (Vulkan, OBLITERATED IQ4_NL) | 11 | 32.0 | 4070 | 16.03 | 11.04 |
| Strata (GSQ-RCO IQ3_S) | 11 | 26.0 | 3538 | 14.03 | 18.59 |
| Strata (OBLITERATED IQ4_NL) | 11 | 24.3 | 4070 | 19.72 | 24.27 |

The system had 4.70 GiB in use before the first engine started.

## Correctness and limitations

- Drafting was off on this card: the setup's probe found no gain from the DFlash 2 drafter, so every arm decoded one token at a time. The reason is the card: the engine's own log says "DFlash 2: needs a wave32 GPU (RDNA): no drafter", and the RX 570 is wave64 (the HIP probe reads warpSize=64).
- GSQ-RCO IQ3_S: llama.cpp's `--fit` put 0 of 49 layers on the card: the model stays in the machine's memory (10884.55 MiB) and the card holds the compute buffers (5780.50 MiB), so the Vulkan arm ran on the CPU's memory with the GPU's compute. The load's own lines are in [fit-gsq.log](fit-gsq.log).
- OBLITERATED IQ4_NL: llama.cpp's `--fit` put 0 of 49 layers on the card: the model stays in the machine's memory (14584.53 MiB) and the card holds the compute buffers (7267.93 MiB), so the Vulkan arm ran on the CPU's memory with the GPU's compute. The load's own lines are in [fit-obliterated.log](fit-obliterated.log).
- One card, one machine and 2 model files: the numbers are this card's, not a class of cards.
- The machine was not isolated: other programs on it may have added small noise.
- Speed is not answer quality: the same two questions were asked on every engine (the answers are in [answers](answers/), one file per engine).
- The Strata arm ran with Strata's own HIP engine; the two llama.cpp arms ran with the pinned upstream build.
- Every row is in [runs.json](runs.json); the exact prompts are in [prompts](prompts/).