def prioritize_experiments(experiments,dependencies):
    priority_list = []
    for ex in experiments :
        for data in dependencies["dependencies"] : 
            if ex["target"] == data["name"] :
                usage = data["usage_percentage"]
                if ex["fault_type"] == "failure":
                    weight = 3
                elif ex["fault_type"] == "latency":
                    weight = 2 
                priority = weight * usage 
                ex["priority"] = priority
                priority_list.append(ex)       
    priority_list.sort(key = lambda ex : ex["priority"],reverse=True)                              
    return priority_list
