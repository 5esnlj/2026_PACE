from jsonschema import Draft202012Validator as V
from pathlib import Path
import json
def load(file):
    return json.loads(Path(__file__).with_name(file).read_text(encoding='utf8'))
schema=load('contracts.json')
V.check_schema(schema)
def validate(name,payload):
    V({'$defs':schema['$defs'],'$ref':'#/$defs/'+name}).validate(payload)
if __name__=='__main__':
    from jsonschema import ValidationError
    examples=load('examples.json')
    for v in examples.values():
        validate(v['contract'],v['payload'])
    validate('Seed',load('seed_data.json'))
    for k,patch in [('ChatRequest',{'lesson':4}),('ChatRequest_4',{'evaluation_id':101}),('TeamViewResponse_4',{'analysis_json':{}}),('ResetRequest',{'confirm':False}),('BOutput',{'validity':3}),('EvaluateRequest',{'lesson':4})]:
        e=examples[k]
        try: validate(e['contract'],dict(e['payload'],**patch))
        except ValidationError: continue
        raise AssertionError(k)
    print(len(examples),'valid examples, seed OK, 6 invalid cases rejected')
