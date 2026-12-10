def generator(dataset):
    experiments=[]
    for data in  dataset:
        if data["safe_to_fail"] == True :
               experiments.append({"target":data["name"],"fault_type":"failure","status":"planned"})
               experiments.append({"target":data["name"],"fault_type":"latency","delay_ms":500,"status":"planned"})
    return experiments