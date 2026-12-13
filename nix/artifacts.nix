{ pkgs }:

let
  fetch = { fileName, url, hash }:
    pkgs.fetchurl {
      name = "source";
      inherit url hash;
      passthru.fileName = fileName;
    };
in
{
  model = fetch {
    fileName = "Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf";
    url = "https://huggingface.co/ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF/resolve/357051619a8805c032e58a9976cea9bddb0832cd/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf";
    hash = "sha256-ijUVN0w82bZaFnexfoBbseMt+OmHVuXw0v4YN9YqpMs=";
  };

  modelObliterated = fetch {
    fileName = "Inkling-2-Mini-OBLITERATED-v2e-IQ4_NL.gguf";
    url = "https://huggingface.co/OBLITERATUS/Inkling-2-Mini-OBLITERATED/resolve/c36a0ec6815b53feb95be185bdab6fac0241bcc0/Inkling-2-Mini-OBLITERATED-v2e-IQ4_NL.gguf";
    hash = "sha256-lLxhcMUlxnpnnEmwHFlrNHTtLrsfV3muG3DA10z3roQ=";
  };

  vision = fetch {
    fileName = "Inkling-2-Mini-Vision-v2.strata";
    url = "https://huggingface.co/strata-engine/Inkling-2-Mini-Strata/resolve/5623ceb47d7a01db827460ce1c23e7818a75661b/Inkling-2-Mini-Vision-v2.strata";
    hash = "sha256-NKF2UFJ2cptYdE/J7kClAFu/+aWQ2OH32+grrzPvB9U=";
  };

  chatTemplate = fetch {
    fileName = "chat_template.jinja";
    url = "https://huggingface.co/strata-engine/Inkling-2-Mini-Strata/resolve/5623ceb47d7a01db827460ce1c23e7818a75661b/chat_template.jinja";
    hash = "sha256-U6kDXzJVlFcEtYV2V8+wDBFlCQwGQcT3gqDL8mjMFtw=";
  };
}
